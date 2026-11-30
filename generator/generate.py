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
from generator.billing import build_invoices, build_payments
from generator.make_messy import make_messy
from generator.reference import build_reference
from generator.simulate import simulate
from generator.targets import build_targets
from generator.validate import validate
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
    opening_customers, opening_subscriptions = build_opening_position(reference)
    history = simulate(reference, opening_customers, opening_subscriptions)
    invoices = build_invoices(history.subscriptions)

    tables = {
        **reference.tables(),
        "customers": history.customers,
        "subscriptions": history.subscriptions,
        "sales_orders": history.sales_orders,
        "targets": build_targets(reference, history.sales_orders, opening_subscriptions),
        "invoices": invoices,
        "payments": build_payments(invoices, history.customers),
        "disconnections": history.disconnections,
        "support_tickets": history.support_tickets,
    }
    validate(tables)  # the clean data must pass before any mess is added

    raw_tables, messy_counts = make_messy(tables)
    manifest = write_raw_files(raw_tables, args.out_dir, messy_counts)
    for name, table in raw_tables.items():
        log.info("%-18s %10s rows", name, f"{len(table):,}")
    log.info("%-18s %10s rows in %d files -> %s", "total",
             f"{manifest['total_rows']:,}", len(manifest["files"]), args.out_dir)
    log.info("messy rows: %s", ", ".join(f"{rule} {count}" for rule, count in messy_counts.items()))


if __name__ == "__main__":
    main()
