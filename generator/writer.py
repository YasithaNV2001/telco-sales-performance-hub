"""Write raw CSV files into reference and monthly folders, plus a manifest.

The manifest lists the row count and SHA-256 hash of every file. Later steps
use it to prove nothing is lost on the way into Snowflake, and to prove that
two runs with the same seed produce identical files.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from generator import config
from generator.schema import MONTHLY_FILES, REFERENCE_FILES

MANIFEST_NAME = "manifest.json"


FILE_DATE_COLUMN = "_file_date"  # optional override for the month folder of a row


def write_raw_files(
    tables: Mapping[str, pd.DataFrame],
    out_dir: Path,
    messy_counts: Mapping[str, int] | None = None,
) -> dict:
    """Write every table that is present and return the manifest."""
    _prepare_output_dir(out_dir)
    files: dict[str, dict[str, int | str]] = {}

    for name, columns in REFERENCE_FILES.items():
        if name in tables:
            relative = f"reference/{name}.csv"
            files[relative] = _write_csv(tables[name].loc[:, list(columns)], out_dir / relative)

    month_folders = _month_folders()
    for name, spec in MONTHLY_FILES.items():
        if name not in tables:
            continue
        table = tables[name]
        exported = table.loc[:, list(spec.columns)]
        date_source = FILE_DATE_COLUMN if FILE_DATE_COLUMN in table else spec.date_column
        folder_of_row = _folder_for_dates(table[date_source])
        parts = {folder: part for folder, part in exported.groupby(folder_of_row, sort=True)}
        for folder in month_folders:
            # Every month gets every file, header-only when there are no rows.
            part = parts.get(folder, exported.iloc[0:0])
            relative = f"{folder}/{name}.csv"
            files[relative] = _write_csv(part, out_dir / relative)

    manifest = {
        "seed": config.SEED,
        "total_rows": sum(int(entry["rows"]) for entry in files.values()),
        "files": files,
        "messy_rows": dict(messy_counts or {}),
    }
    (out_dir / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    return manifest


def _prepare_output_dir(out_dir: Path) -> None:
    """Start from an empty folder, but never delete a folder this script did not create."""
    if out_dir.exists() and any(out_dir.iterdir()):
        if not (out_dir / MANIFEST_NAME).exists():
            raise FileExistsError(
                f"{out_dir} is not empty and has no {MANIFEST_NAME}; refusing to overwrite it."
            )
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)


def _month_folders() -> list[str]:
    months = pd.date_range(config.START_MONTH, config.END_MONTH, freq="MS")
    return [month.strftime("%Y-%m") for month in months]


def _folder_for_dates(dates: pd.Series) -> pd.Series:
    """Month folder per row; anything before the window goes to the first month."""
    months = dates.dt.to_period("M").dt.to_timestamp()
    first, last = pd.Timestamp(config.START_MONTH), pd.Timestamp(config.END_MONTH)
    if months.isna().any() or (months > last).any():
        raise ValueError(f"Missing dates or dates after {config.END_MONTH} in {dates.name!r}.")
    return months.where(months >= first, first).dt.strftime("%Y-%m")


def _write_csv(frame: pd.DataFrame, path: Path) -> dict[str, int | str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(
        path,
        index=False,
        encoding="utf-8",
        lineterminator="\n",
        date_format="%Y-%m-%d",
        float_format="%.2f",
    )
    return {"rows": len(frame), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
