"""Copy small samples of the raw files into data/sample/ for the repository.

The full raw data (about 1.2 million rows) is not kept in Git. The samples
show the exact raw format of every file, defects included: reference files
in full, the first rows of each file from one monthly folder, and the manifest.

Usage, from the project root (after python -m generator.generate):
    python -m generator.samples
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from generator import config
from generator.schema import MONTHLY_FILES, REFERENCE_FILES
from generator.writer import MANIFEST_NAME

SAMPLE_DIR = config.PROJECT_ROOT / "data" / "sample"
SAMPLE_MONTH = "2026-10"
SAMPLE_ROWS = 100

log = logging.getLogger("generator")


def write_samples(raw_dir: Path = config.RAW_DIR, sample_dir: Path = SAMPLE_DIR) -> None:
    if not (raw_dir / MANIFEST_NAME).exists():
        raise FileNotFoundError(f"No {MANIFEST_NAME} in {raw_dir}; run python -m generator.generate first.")

    for old in [*sample_dir.glob("**/*.csv"), sample_dir / MANIFEST_NAME]:
        old.unlink(missing_ok=True)

    for name in REFERENCE_FILES:
        _copy_head(raw_dir / "reference" / f"{name}.csv", sample_dir / "reference" / f"{name}.csv")
    for name in MONTHLY_FILES:
        _copy_head(
            raw_dir / SAMPLE_MONTH / f"{name}.csv", sample_dir / SAMPLE_MONTH / f"{name}.csv",
            rows=SAMPLE_ROWS,
        )
    shutil.copyfile(raw_dir / MANIFEST_NAME, sample_dir / MANIFEST_NAME)
    log.info("Samples written to %s", sample_dir)


def _copy_head(source: Path, target: Path, rows: int | None = None) -> None:
    """Copy the header and the first `rows` data lines byte for byte (all lines if None)."""
    lines = source.read_bytes().splitlines(keepends=True)
    keep = lines if rows is None else lines[: rows + 1]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"".join(keep))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    write_samples()
