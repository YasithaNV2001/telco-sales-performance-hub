"""Load model results from data/predictions/ into Snowflake's ML schema.

Usage, from the project root:
    python -m scripts.write_predictions           # check the files, then load them
    python -m scripts.write_predictions --check   # check the files only; no Snowflake

The analysis notebooks write three result files. Each holds one period: one
score month, or one forecast date. Loading a file replaces that period's rows
in a single transaction (delete, then insert from a temporary table), so a
second run with the same files leaves the tables exactly as they were. Every
load is logged in ML.MODEL_RUNS with the file's SHA-256, and the rows in
Snowflake are counted again before the run reports success.

Run snowflake/12_ml_tables.sql once first, to create the tables.

Exit codes: 0 success, 1 check or load failed, 2 settings problem.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from snowflake.connector import SnowflakeConnection
from snowflake.connector.errors import Error as SnowflakeError
from snowflake.connector.pandas_tools import write_pandas

from scripts.connection import PROJECT_ROOT, SettingsError, connect

PREDICTIONS_DIR = PROJECT_ROOT / "data" / "predictions"


@dataclass(frozen=True)
class Target:
    """One result file and the ML table it is loaded into."""

    file: str
    table: str
    period: str                      # column holding the one period the file covers
    columns: tuple[str, ...]         # loaded columns, in table order
    key: tuple[str, ...]             # unique per row
    dates: tuple[str, ...] = ()      # columns stored as DATE
    probabilities: tuple[str, ...] = ()


TARGETS = (
    Target("churn_scores.parquet", "CHURN_SCORES", "score_month",
           ("score_month", "subscription_id", "customer_id", "account_manager_id", "product_code",
            "monthly_bill", "churn_probability", "risk_band", "risk_rank", "main_reason", "model_name"),
           key=("score_month", "subscription_id"), dates=("score_month",), probabilities=("churn_probability",)),
    Target("cross_sell_list.parquet", "CROSS_SELL_LIST", "score_month",
           ("score_month", "account_manager_id", "customer_id", "segment", "product_code", "purchase_probability",
            "typical_mrr", "expected_mrr", "rank_in_book", "model_name"),
           key=("score_month", "customer_id", "product_code"), dates=("score_month",),
           probabilities=("purchase_probability",)),
    Target("sales_forecast.parquet", "SALES_FORECAST", "made_on",
           ("made_on", "forecast_month", "product_code", "forecast_orders", "lower_80", "upper_80",
            "same_month_last_year", "model_name"),
           key=("made_on", "forecast_month", "product_code"), dates=("made_on", "forecast_month")),
)


class LoadError(RuntimeError):
    """A result file failed its checks, or Snowflake did not end up with the expected rows."""


@dataclass
class Prepared:
    target: Target
    frame: pd.DataFrame
    period: pd.Timestamp
    model_name: str
    sha256: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load model results into the ML schema.")
    parser.add_argument("--check", action="store_true", help="check the files only; do not connect")
    return parser.parse_args()


def prepare(target: Target) -> Prepared:
    """Read one result file and check it before anything is sent."""
    path = PREDICTIONS_DIR / target.file
    if not path.is_file():
        raise LoadError(f"{path.relative_to(PROJECT_ROOT).as_posix()} is missing: run its notebook first")
    frame = pd.read_parquet(path)
    problems = []
    missing = [column for column in target.columns if column not in frame.columns]
    if missing:
        raise LoadError(f"{target.file}: missing columns {', '.join(missing)}")
    frame = frame[list(target.columns)].copy()

    nullable = {"same_month_last_year"}
    nulls = [column for column in target.columns if column not in nullable and frame[column].isna().any()]
    if nulls:
        problems.append(f"empty values in {', '.join(nulls)}")
    if frame.duplicated(list(target.key)).any():
        problems.append(f"{int(frame.duplicated(list(target.key)).sum())} duplicate keys")
    periods = frame[target.period].unique()
    if len(periods) != 1:
        problems.append(f"{len(periods)} values in {target.period}, expected one")
    for column in target.probabilities:
        if not frame[column].between(0, 1).all():
            problems.append(f"{column} outside 0-1")
    models = frame["model_name"].unique()
    if len(models) != 1:
        problems.append(f"{len(models)} model names, expected one")
    if problems:
        raise LoadError(f"{target.file}: " + "; ".join(problems))

    for column in target.dates:
        frame[column] = pd.to_datetime(frame[column]).dt.date   # stored as DATE, not a timestamp
    frame.columns = [column.upper() for column in frame.columns]
    return Prepared(target, frame, pd.Timestamp(periods[0]), str(models[0]),
                    hashlib.sha256(path.read_bytes()).hexdigest())


def load(conn: SnowflakeConnection, item: Prepared) -> int:
    """Replace the period's rows in one transaction, log the load and return the rows now in the table."""
    target, stage = item.target, f"{item.target.table}_LOAD"
    columns = ", ".join(column.upper() for column in target.columns)
    period = item.period.date()

    # A temporary table lives only for this session; write_pandas bulk-loads it as Parquet.
    ok, _, rows, _ = write_pandas(conn, item.frame, stage, auto_create_table=True, table_type="temporary",
                                  overwrite=True, quote_identifiers=False)
    if not ok or rows != len(item.frame):
        raise LoadError(f"{target.table}: staged {rows} of {len(item.frame)} rows")

    with conn.cursor() as cur:
        try:
            cur.execute("BEGIN")
            cur.execute(f"DELETE FROM {target.table} WHERE {target.period.upper()} = %s", (period,))
            cur.execute(f"INSERT INTO {target.table} ({columns}) SELECT {columns} FROM {stage}")
            cur.execute(
                "INSERT INTO MODEL_RUNS (TARGET_TABLE, PERIOD, MODEL_NAME, ROWS_LOADED, SOURCE_FILE, FILE_SHA256) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (target.table, period, item.model_name, len(item.frame), target.file, item.sha256),
            )
            cur.execute("COMMIT")
        except SnowflakeError:
            cur.execute("ROLLBACK")
            raise
        cur.execute(f"SELECT COUNT(*) FROM {target.table} WHERE {target.period.upper()} = %s", (period,))
        loaded = cur.fetchone()[0]
    if loaded != len(item.frame):
        raise LoadError(f"{target.table}: {loaded} rows in Snowflake for {period}, {len(item.frame)} in the file")
    return loaded


def check_tables(conn: SnowflakeConnection) -> None:
    with conn.cursor() as cur:
        cur.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = 'ML'")
        existing = {name for (name,) in cur.fetchall()}
    missing = [name for name in [t.table for t in TARGETS] + ["MODEL_RUNS"] if name not in existing]
    if missing:
        raise LoadError(f"ML tables missing: {', '.join(missing)}. Run snowflake/12_ml_tables.sql first.")


def main() -> int:
    args = parse_args()
    try:
        prepared = [prepare(target) for target in TARGETS]
        for item in prepared:
            print(f"checked  {item.target.file:<26} {len(item.frame):>7,} rows  "
                  f"{item.target.period} {item.period:%Y-%m-%d}  {item.model_name}")
        if args.check:
            return 0

        with connect(query_tag="telco-hub:write_predictions") as conn:
            with conn.cursor() as cur:
                cur.execute("USE SCHEMA ML")
            check_tables(conn)
            for item in prepared:
                rows = load(conn, item)
                print(f"loaded   ML.{item.target.table:<23} {rows:>7,} rows for {item.period:%Y-%m-%d}")
    except SettingsError as exc:
        print(f"Settings problem: {exc}", file=sys.stderr)
        return 2
    except (LoadError, SnowflakeError, OSError) as exc:
        print(f"Load stopped: {exc}", file=sys.stderr)
        return 1

    print("Done: every table holds exactly the rows in its file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
