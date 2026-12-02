"""Read Snowflake tables into pandas for analysis.

Each table is looked for in three places, in this order:

1. the local cache (data/cache/), written the first time a table is read;
2. Snowflake, through the project's key-pair connection;
3. the newest Phase 6 backup (data/backup/YYYY-MM-DD/), so the notebooks
   keep working when Snowflake is not available.

Money arrives from Snowflake as exact decimals. The cache keeps them exact;
frames returned for analysis use floats, which are fast and precise enough
for charts and models. Audit columns (names starting with "_") are dropped and
column names are lower-case.

Usage:
    from analytics.data import load, load_all

    invoices = load("fact_invoices")
    tables = load_all(["dim_customer", "fact_sales_orders"])
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from analytics.config import BACKUP_ROOT, CACHE_DIR

SOURCE_KEY = b"telco_hub_source"


class DataUnavailable(RuntimeError):
    """A table is not in the cache, not reachable in Snowflake and not in any backup."""


def load(name: str, schema: str = "MART", refresh: bool = False) -> pd.DataFrame:
    """One table or view as a DataFrame. refresh=True reads it from Snowflake again."""
    return load_all([name], schema=schema, refresh=refresh)[name.lower()]


def load_all(names: Iterable[str], schema: str = "MART", refresh: bool = False) -> dict[str, pd.DataFrame]:
    """Several tables at once, opening at most one Snowflake connection."""
    names = [name.lower() for name in names]
    tables: dict[str, pa.Table] = {}
    if not refresh:
        tables = {name: _read_cache(schema, name) for name in names if _cache_path(schema, name).is_file()}

    missing = [name for name in names if name not in tables]
    if missing:
        tables.update(_fetch(schema, missing))

    frames = {}
    for name in names:
        table = tables[name]
        frames[name] = _to_frame(table)
        source = (table.schema.metadata or {}).get(SOURCE_KEY, b"unknown").decode()
        print(f"{schema.lower()}.{name:<28} {table.num_rows:>9,} rows  {source}")
    return frames


def _fetch(schema: str, names: list[str]) -> dict[str, pa.Table]:
    """Read from Snowflake if possible, otherwise from the newest backup; cache the result."""
    try:
        tables = _from_snowflake(schema, names)
        label = f"from Snowflake, read {datetime.now():%Y-%m-%d}"
    except Exception as exc:  # no settings, no network or the account is closed
        print(f"Snowflake not available ({type(exc).__name__}); using the newest backup.")
        tables, folder = _from_backup(schema, names)
        label = f"from backup {folder}"

    cached = {}
    for name, table in tables.items():
        table = table.replace_schema_metadata({**(table.schema.metadata or {}), SOURCE_KEY: label.encode()})
        path = _cache_path(schema, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, path)
        cached[name] = _read_cache(schema, name)
    return cached


def _from_snowflake(schema: str, names: list[str]) -> dict[str, pa.Table]:
    # Imported here so the backup path works without Snowflake settings.
    from scripts.connection import connect

    tables = {}
    with connect(query_tag="telco-hub:analytics") as conn, conn.cursor() as cur:
        conn.arrow_number_to_decimal = True  # keep money exact in the cache
        for name in names:
            cur.execute(f"SELECT * FROM {schema}.{name.upper()}")
            tables[name] = cur.fetch_arrow_all(force_return_table=True)
    return tables


def _from_backup(schema: str, names: list[str]) -> tuple[dict[str, pa.Table], str]:
    folders = sorted(path for path in BACKUP_ROOT.glob("*/") if (path / schema.lower()).is_dir())
    if not folders:
        raise DataUnavailable(f"No backup with a {schema} folder under {BACKUP_ROOT}")
    folder = folders[-1]
    tables = {}
    for name in names:
        path = folder / schema.lower() / f"{name}.parquet"
        if not path.is_file():
            raise DataUnavailable(f"{schema}.{name} is not in Snowflake or in backup {folder.name}")
        tables[name] = pq.read_table(path)
    return tables, folder.name


def _cache_path(schema: str, name: str):
    return CACHE_DIR / schema.lower() / f"{name}.parquet"


def _read_cache(schema: str, name: str) -> pa.Table:
    return pq.read_table(_cache_path(schema, name))


def _to_frame(table: pa.Table) -> pd.DataFrame:
    """Drop audit columns, turn decimals into floats and dates into datetimes, lower-case names."""
    keep = [name for name in table.column_names if not name.startswith("_")]
    table = table.select(keep)
    fields = [
        pa.field(f.name, pa.float64()) if pa.types.is_decimal(f.type) else f
        for f in table.schema
    ]
    table = table.cast(pa.schema(fields))
    frame = table.to_pandas(date_as_object=False)
    frame.columns = [name.lower() for name in frame.columns]
    return frame
