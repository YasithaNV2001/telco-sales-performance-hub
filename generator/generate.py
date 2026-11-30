"""Produce the raw NexaTel Lanka dataset.

Usage, from the project root:
    python -m generator.generate                      # writes data/raw/
    python -m generator.generate --out-dir <folder>   # writes somewhere else
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from generator import config
from generator.accounts import build_opening_position
from generator.reference import build_reference
from generator.writer import write_raw_files

log = logging.getLogger("generator")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Produce the simulated raw dataset.")
    parser.add_argument(
        "--out-dir", type=Path, default=config.RAW_DIR,
        help=f"output folder (default: {config.RAW_DIR})",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    reference = build_reference()
    customers, subscriptions = build_opening_position(reference)
    tables = {**reference.tables(), "customers": customers, "subscriptions": subscriptions}

    manifest = write_raw_files(tables, args.out_dir)
    for name, table in tables.items():
        log.info("%-18s %10s rows", name, f"{len(table):,}")
    log.info("%-18s %10s rows in %d files -> %s", "total",
             f"{manifest['total_rows']:,}", len(manifest["files"]), args.out_dir)


if __name__ == "__main__":
    main()
