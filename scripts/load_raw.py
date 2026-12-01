"""Upload the raw files to Snowflake and load them into the RAW tables.

Usage, from the project root:
    python -m scripts.load_raw                    # reference files + Dec 2024 to Oct 2026
    python -m scripts.load_raw --month 2026-11    # one further month

Steps:
  1. Check the files locally: each folder holds exactly the files in the
     manifest, each file's SHA-256 matches, and every row has as many fields
     as its header.
  2. Check each file's header against its RAW table's columns.
  3. PUT the files to @RAW.LANDING, one folder per month, gzip-compressed.
  4. COPY INTO each RAW table. Snowflake remembers which files every table has
     loaded, so a re-run loads nothing twice.
  5. Load the manifest into RAW.MANIFEST, for snowflake/04_raw_reconcile.sql.

Exit codes: 0 success, 1 a check or load failed, 2 settings problem.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from snowflake.connector.cursor import SnowflakeCursor
from snowflake.connector.errors import Error as SnowflakeError

from scripts.connection import PROJECT_ROOT, SettingsError, connect

RAW_DIR = PROJECT_ROOT / "data" / "raw"
MANIFEST_FILE = RAW_DIR / "manifest.json"
REFERENCE_FOLDER = "reference"
# The last month is held back, to be loaded later as a monthly incremental update.
DEFAULT_THROUGH = "2026-10"

STAGE = "@RAW.LANDING"
AUDIT_COLUMNS = ("_SOURCE_FILE", "_FILE_ROW", "_LOADED_AT")
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
MAX_PROBLEMS_SHOWN = 10

Folders = dict[str, list[str]]  # folder -> manifest paths such as "2025-01/sales_orders.csv"


class LoadError(RuntimeError):
    """A check failed before or during the load."""


def month_arg(value: str) -> str:
    if not MONTH_PATTERN.match(value):
        raise argparse.ArgumentTypeError("use the form YYYY-MM, for example 2026-11")
    return value


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load the raw files into the RAW tables.")
    which = parser.add_mutually_exclusive_group()
    which.add_argument(
        "--through", type=month_arg, default=DEFAULT_THROUGH,
        help="load every month up to and including this one (default: %(default)s)",
    )
    which.add_argument("--month", type=month_arg, help="load only this month")
    return parser.parse_args()


# --- Local checks -------------------------------------------------------------

def select_folders(manifest_files: dict[str, Any], args: argparse.Namespace) -> Folders:
    """Group the manifest's files by folder: the reference folder plus the chosen months."""
    folders: Folders = defaultdict(list)
    for rel_path in manifest_files:
        folder = rel_path.split("/", 1)[0]
        if folder == REFERENCE_FOLDER:
            wanted = True
        elif args.month:
            wanted = folder == args.month
        else:
            wanted = folder <= args.through  # YYYY-MM strings sort by date
        if wanted:
            folders[folder].append(rel_path)
    if args.month and args.month not in folders:
        raise LoadError(f"The manifest has no files for {args.month}.")
    return dict(sorted(folders.items()))


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def read_header_and_check_rows(path: Path) -> tuple[list[str], list[int]]:
    """Return the header (upper case) and the line numbers of rows with the wrong field count."""
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.reader(file)
        header = [name.strip().upper() for name in next(reader)]
        bad_lines = [reader.line_num for row in reader if len(row) != len(header)]
    return header, bad_lines


def check_files(folders: Folders, manifest_files: dict[str, Any]) -> dict[str, list[str]]:
    """Run every local check; return each file's header. Raise LoadError listing the problems."""
    problems: list[str] = []
    headers: dict[str, list[str]] = {}
    for folder, rel_paths in folders.items():
        on_disk = {path.name for path in (RAW_DIR / folder).glob("*.csv")}
        expected = {Path(rel_path).name for rel_path in rel_paths}
        problems += [f"{folder}/{name}: not in the manifest" for name in sorted(on_disk - expected)]
        problems += [f"{folder}/{name}: missing" for name in sorted(expected - on_disk)]

        for rel_path in rel_paths:
            path = RAW_DIR / rel_path
            if not path.is_file():
                continue
            if sha256(path) != manifest_files[rel_path]["sha256"]:
                problems.append(f"{rel_path}: content differs from the manifest")
            header, bad_lines = read_header_and_check_rows(path)
            if bad_lines:
                problems.append(f"{rel_path}: wrong number of fields on lines {bad_lines[:5]}")
            headers[rel_path] = header
    raise_if(problems, "The raw files don't match the manifest")
    return headers


def raise_if(problems: list[str], title: str) -> None:
    if problems:
        shown = "\n  ".join(problems[:MAX_PROBLEMS_SHOWN])
        more = len(problems) - MAX_PROBLEMS_SHOWN
        raise LoadError(f"{title}:\n  {shown}" + (f"\n  ... and {more} more" if more > 0 else ""))


# --- Snowflake steps ----------------------------------------------------------

def result_rows(cur: SnowflakeCursor) -> list[dict[str, Any]]:
    """Fetch a result as dicts keyed by lower-case column name."""
    names = [column.name.lower() for column in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


def raw_table_columns(cur: SnowflakeCursor) -> dict[str, list[str]]:
    """Data columns of every RAW table, in order, without the audit columns."""
    cur.execute(
        "SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = 'RAW' ORDER BY TABLE_NAME, ORDINAL_POSITION"
    )
    columns: dict[str, list[str]] = defaultdict(list)
    for table, column in cur.fetchall():
        if column not in AUDIT_COLUMNS:
            columns[table].append(column)
    return columns


def match_tables(headers: dict[str, list[str]], columns: dict[str, list[str]]) -> dict[str, list[str]]:
    """Map each file type to its RAW table, checking every file's header against the table."""
    problems: list[str] = []
    tables: dict[str, list[str]] = {}
    for rel_path, header in headers.items():
        table = Path(rel_path).stem.upper()
        if table not in columns:
            problems.append(f"{rel_path}: no table RAW.{table} (run snowflake/03_raw_objects.sql)")
        elif header != columns[table]:
            problems.append(f"{rel_path}: header {header} differs from RAW.{table} {columns[table]}")
        else:
            tables[table] = columns[table]
    raise_if(problems, "File headers don't match the RAW tables")
    return dict(sorted(tables.items()))


def file_uri(path: Path) -> str:
    uri = "file://" + path.as_posix()
    if "'" in uri:
        raise LoadError(f"Paths containing a quote can't be uploaded: {path}")
    return uri


def upload(cur: SnowflakeCursor, folders: Folders) -> Counter[str]:
    """PUT each folder's CSV files, then the manifest. Files already staged are skipped."""
    statuses: Counter[str] = Counter()
    puts = [(f"{file_uri(RAW_DIR / folder)}/*.csv", f"{STAGE}/{folder}/") for folder in folders]
    puts.append((file_uri(MANIFEST_FILE), f"{STAGE}/"))
    for source, target in puts:
        cur.execute(f"PUT '{source}' {target} AUTO_COMPRESS = TRUE OVERWRITE = FALSE")
        statuses.update(row["status"] for row in result_rows(cur))
    # Keep the stage's directory table, used by the reconciliation, in step with its files.
    cur.execute(f"ALTER STAGE {STAGE.lstrip('@')} REFRESH")
    return statuses


def copy_table(cur: SnowflakeCursor, table: str, columns: list[str]) -> tuple[int, int]:
    """COPY a table's staged files; return (files loaded now, rows loaded now)."""
    positions = ", ".join(f"${i}" for i in range(1, len(columns) + 1))
    cur.execute(f"""
        COPY INTO RAW.{table} ({", ".join(columns)}, _SOURCE_FILE, _FILE_ROW)
        FROM (SELECT {positions}, METADATA$FILENAME, METADATA$FILE_ROW_NUMBER FROM {STAGE})
        PATTERN = '.*/{table.lower()}[.]csv[.]gz'
        FILE_FORMAT = (FORMAT_NAME = 'RAW.CSV_FMT')
        ON_ERROR = ABORT_STATEMENT
    """)
    # Files loaded before are skipped silently; with none new, the result is one status row.
    loaded = [row for row in result_rows(cur) if "rows_loaded" in row]
    failed = [row["file"] for row in loaded if row["status"] != "LOADED"]
    if failed:
        raise LoadError(f"RAW.{table}: files not fully loaded: {failed}")
    return len(loaded), sum(row["rows_loaded"] for row in loaded)


def copy_manifest(cur: SnowflakeCursor) -> int:
    """Load the manifest document into RAW.MANIFEST; return 1 if it was new, else 0."""
    cur.execute(f"""
        COPY INTO RAW.MANIFEST (DOC, _SOURCE_FILE)
        FROM (SELECT $1, METADATA$FILENAME FROM {STAGE})
        FILES = ('manifest.json.gz')
        FILE_FORMAT = (FORMAT_NAME = 'RAW.JSON_FMT')
    """)
    return sum(1 for row in result_rows(cur) if row.get("status") == "LOADED")


# --- Main ---------------------------------------------------------------------

def main() -> int:
    args = parse_args()
    started = time.perf_counter()
    try:
        manifest = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
        folders = select_folders(manifest["files"], args)
        n_files = sum(len(paths) for paths in folders.values())
        months = [folder for folder in folders if folder != REFERENCE_FOLDER]
        span = months[0] if len(months) == 1 else f"{months[0]} to {months[-1]}"
        print(f"Checking {n_files} files: reference + {len(months)} "
              f"month{'s' if len(months) != 1 else ''} ({span})")
        headers = check_files(folders, manifest["files"])
        print("  ok: names, SHA-256, field counts")

        with connect(query_tag="telco-hub:load_raw") as conn, conn.cursor() as cur:
            cur.execute("USE SCHEMA RAW")
            tables = match_tables(headers, raw_table_columns(cur))
            print(f"  ok: headers match {len(tables)} RAW tables")

            statuses = upload(cur, folders)
            print(f"Uploaded to {STAGE}: " + ", ".join(
                f"{count} {status.lower()}" for status, count in sorted(statuses.items())))

            files_per_table = Counter(Path(path).stem.upper() for path in headers)
            print("Loading RAW tables (files and rows loaded now):")
            total_files = total_rows = 0
            for table, columns in tables.items():
                files, rows = copy_table(cur, table, columns)
                total_files += files
                total_rows += rows
                skipped = files_per_table[table] - files
                note = f"  ({skipped} already loaded)" if skipped else ""
                print(f"  {table:<18} {files:>3} files {rows:>10,} rows{note}")
            manifest_rows = copy_manifest(cur)
    except FileNotFoundError as exc:
        print(f"Missing file: {exc.filename}. Run python -m generator.generate first.", file=sys.stderr)
        return 1
    except SettingsError as exc:
        print(f"Settings problem: {exc}", file=sys.stderr)
        return 2
    except (LoadError, SnowflakeError) as exc:
        print(f"Load stopped: {exc}", file=sys.stderr)
        return 1

    print(f"Done in {time.perf_counter() - started:.0f} s: {total_rows:,} rows from {total_files} files"
          f"{'; manifest loaded' if manifest_rows else ''}.")
    print("Next: run snowflake/04_raw_reconcile.sql to compare every table with the manifest.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
