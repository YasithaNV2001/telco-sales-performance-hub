"""Export summary tables for Excel and back up the marts to Parquet.

Usage, from the project root:
    python -m scripts.export_marts               # summary CSVs and a backup
    python -m scripts.export_marts --no-backup   # summary CSVs only

Exports go to data/exports/: small CSVs that the Excel workbooks use, kept in
Git. Rows are sorted and the files hold no timestamps, so re-exporting
unchanged data gives identical files.

The backup goes to data/backup/YYYY-MM-DD/ and stays on this PC. It holds every
MART table, the main KPI and commission views and the data quality results, as
Parquet with exact decimals, so reporting and analysis keep working after the
Snowflake trial ends. Each file is read back and its row count compared with
Snowflake before the run reports success.

Exit codes: 0 success, 1 export or check failed, 2 settings problem.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from snowflake.connector.cursor import SnowflakeCursor
from snowflake.connector.errors import Error as SnowflakeError

from scripts.connection import PROJECT_ROOT, SettingsError, connect

EXPORT_DIR = PROJECT_ROOT / "data" / "exports"
BACKUP_ROOT = PROJECT_ROOT / "data" / "backup"

# Summary tables for Excel: file name -> query. Every query sets its row order.
EXPORTS: dict[str, str] = {
    "kpi_am_product_month": """
        SELECT k.MONTH_START, a.PROVINCE_NAME, a.DISTRICT_NAME, a.PARTNER_NAME,
               k.ACCOUNT_MANAGER_ID, a.ACCOUNT_MANAGER_NAME, k.PRODUCT_CODE, p.PRODUCT_NAME,
               k.SALES_UNITS, k.TARGET_UNITS, k.SALES_MRR, k.TARGET_MRR, k.UPGRADE_ORDERS,
               k.REVENUE, k.COLLECTED, k.ACTIVE_SUBSCRIPTIONS, k.DISCONNECTIONS, k.LOST_MRR
        FROM MART.KPI_AM_PRODUCT_MONTH k
        JOIN MART.DIM_ACCOUNT_MANAGER a ON a.ACCOUNT_MANAGER_ID = k.ACCOUNT_MANAGER_ID
        JOIN MART.DIM_PRODUCT p         ON p.PRODUCT_CODE = k.PRODUCT_CODE
        ORDER BY k.MONTH_START, k.ACCOUNT_MANAGER_ID, k.PRODUCT_CODE""",
    "commission_monthly": """
        SELECT * FROM MART.COMMISSION_MONTHLY ORDER BY MONTH_START, ACCOUNT_MANAGER_ID""",
    "commission_tiers": """
        SELECT * FROM MART.COMMISSION_TIERS ORDER BY MIN_ACHIEVEMENT_PCT""",
    "commission_collection_gate": """
        SELECT * FROM MART.COMMISSION_COLLECTION_GATE ORDER BY MIN_COLLECTION_PCT""",
    "campaign_results": """
        SELECT * FROM MART.CAMPAIGN_RESULTS ORDER BY START_DATE""",
}

# Views worth keeping besides the tables: they hold the agreed KPI and commission logic.
BACKUP_VIEWS = ("MART.KPI_AM_PRODUCT_MONTH", "MART.KPI_HIERARCHY_MONTH",
                "MART.COMMISSION_MONTHLY", "MART.CAMPAIGN_RESULTS")
# Subscriptions hold start dates that the marts do not, and the churn model needs them.
BACKUP_EXTRA_TABLES = ("CLEAN.DQ_RESULTS", "CLEAN.SUBSCRIPTIONS")


class ExportError(RuntimeError):
    """An export or backup check failed."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export summary CSVs and back up the marts.")
    parser.add_argument("--no-backup", action="store_true", help="write the summary CSVs only")
    return parser.parse_args()


def fetch(cur: SnowflakeCursor, sql: str) -> pa.Table:
    """Run a query and return its rows as an Arrow table (exact decimals, real dates)."""
    cur.execute(sql)
    return cur.fetch_arrow_all(force_return_table=True)


def write_csv(table: pa.Table, path: Path) -> None:
    """Write a CSV with lower-case headers, ISO dates and exact decimals."""
    frame = table.to_pandas()
    frame.columns = [name.lower() for name in frame.columns]
    frame.to_csv(path, index=False, lineterminator="\n", encoding="utf-8")


def export_summaries(cur: SnowflakeCursor) -> dict[str, int]:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    rows: dict[str, int] = {}
    for name, sql in EXPORTS.items():
        table = fetch(cur, sql)
        write_csv(table, EXPORT_DIR / f"{name}.csv")
        rows[name] = table.num_rows
    return rows


def backup_objects(cur: SnowflakeCursor) -> list[str]:
    """Every base table in MART, plus the listed views and extra tables."""
    cur.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
                "WHERE TABLE_SCHEMA = 'MART' AND TABLE_TYPE = 'BASE TABLE' ORDER BY TABLE_NAME")
    tables = [f"MART.{name}" for (name,) in cur.fetchall()]
    return tables + list(BACKUP_VIEWS) + list(BACKUP_EXTRA_TABLES)


def back_up(cur: SnowflakeCursor) -> tuple[Path, dict[str, int]]:
    """Write each object to Parquet, read it back and check the row count against Snowflake."""
    folder = BACKUP_ROOT / date.today().isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    problems: list[str] = []
    for name in backup_objects(cur):
        schema, obj = name.lower().split(".")
        path = folder / schema / f"{obj}.parquet"
        path.parent.mkdir(exist_ok=True)
        pq.write_table(fetch(cur, f"SELECT * FROM {name}"), path)

        cur.execute(f"SELECT COUNT(*) FROM {name}")
        expected = cur.fetchone()[0]
        restored = pq.read_metadata(path).num_rows
        if restored != expected:
            problems.append(f"{name}: {restored} rows in the backup, {expected} in Snowflake")
        counts[f"{schema}/{obj}"] = restored

    if problems:
        raise ExportError("Backup check failed:\n  " + "\n  ".join(problems))
    manifest = {"created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "files": {f"{key}.parquet": {"rows": rows} for key, rows in counts.items()}}
    (folder / "backup_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return folder, counts


def main() -> int:
    args = parse_args()
    started = time.perf_counter()
    try:
        with connect(query_tag="telco-hub:export_marts") as conn, conn.cursor() as cur:
            conn.arrow_number_to_decimal = True   # money stays exact, not floating point
            cur.execute("USE SCHEMA MART")

            rows = export_summaries(cur)
            print(f"Exported to {EXPORT_DIR.relative_to(PROJECT_ROOT).as_posix()}/:")
            for name, count in rows.items():
                print(f"  {name + '.csv':<32} {count:>7,} rows")

            if not args.no_backup:
                folder, counts = back_up(cur)
                total = sum(counts.values())
                print(f"Backed up {len(counts)} tables and views ({total:,} rows) to "
                      f"{folder.relative_to(PROJECT_ROOT).as_posix()}/; every row count matches Snowflake.")
    except SettingsError as exc:
        print(f"Settings problem: {exc}", file=sys.stderr)
        return 2
    except (ExportError, SnowflakeError, OSError) as exc:
        print(f"Export stopped: {exc}", file=sys.stderr)
        return 1

    print(f"Done in {time.perf_counter() - started:.0f} s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
