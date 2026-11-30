"""Damage raw copies of the tables the way real source extracts are damaged.

The clean tables are validated first; this module then changes copies of a
few tables in ways the CLEAN layer must handle. Every rule reports how many
rows it touched, so the data quality checks can be reconciled exactly.

A working column `_file_date` tells the writer which month folder a row goes
to when the visible date is text or the row arrived late.
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pandas as pd

from generator import config
from generator.common import stream

RATES = config.MESSY_RATES


def make_messy(tables: Mapping[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], dict[str, int]]:
    """Return messy copies of the tables and the number of rows each rule touched."""
    rng = stream("messy")
    messy = dict(tables)
    counts: dict[str, int] = {}

    messy["customers"], counts["customers.district_name_variants"] = _district_variants(
        tables["customers"], rng
    )

    orders = tables["sales_orders"].assign(_file_date=tables["sales_orders"]["order_date"])
    orders, counts["sales_orders.missing_account_manager"] = _blank_values(
        orders, "account_manager_id", RATES["missing_account_manager"], rng
    )
    orders, counts["sales_orders.day_first_dates"] = _day_first_dates(orders, "order_date", rng)
    messy["sales_orders"], counts["sales_orders.duplicate_rows"] = _duplicate_rows(
        orders, "order_id", RATES["duplicate_orders"], rng
    )

    payments = tables["payments"].assign(_file_date=tables["payments"]["payment_date"])
    payments, counts["payments.late_october_rows_in_november_file"] = _late_october(payments, rng)
    payments, counts["payments.text_amounts"], counts["payments.zero_or_negative_amounts"] = (
        _amounts_as_text(payments, rng)
    )
    messy["payments"], counts["payments.duplicate_rows"] = _duplicate_rows(
        payments, "payment_id", RATES["duplicate_payments"], rng
    )

    messy["support_tickets"], counts["support_tickets.orphan_customer_ids"] = _orphan_customers(
        tables["support_tickets"], tables["customers"], rng
    )
    return messy, counts


def _pick(rng: np.random.Generator, population: int, rate: float) -> np.ndarray:
    """Distinct row positions, about `rate` of the population, in ascending order."""
    return np.sort(rng.choice(population, size=round(population * rate), replace=False))


def _district_variants(customers: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, int]:
    """District typed several ways: COLOMBO, colombo, Colmbo, ' Colombo '."""
    picked = _pick(rng, len(customers), RATES["district_variants"])
    district = customers["district"].to_numpy(dtype=object).copy()
    styles = rng.choice(["upper", "lower", "typo", "spaces"], size=len(picked))
    for position, style in zip(picked, styles):
        name = district[position]
        district[position] = {
            "upper": name.upper(),
            "lower": name.lower(),
            "typo": config.DISTRICT_TYPOS.get(name, name.upper()),
            "spaces": f" {name} ",
        }[style]
    return customers.assign(district=district), len(picked)


def _blank_values(
    frame: pd.DataFrame, column: str, rate: float, rng: np.random.Generator
) -> tuple[pd.DataFrame, int]:
    picked = _pick(rng, len(frame), rate)
    values = frame[column].to_numpy(dtype=object).copy()
    values[picked] = ""
    return frame.assign(**{column: values}), len(picked)


def _day_first_dates(
    frame: pd.DataFrame, column: str, rng: np.random.Generator
) -> tuple[pd.DataFrame, int]:
    """Most dates as 2026-03-14, a few as 14/03/2026 from another source system."""
    dates = frame[column]
    text = dates.dt.strftime("%Y-%m-%d").to_numpy(dtype=object)
    picked = _pick(rng, len(frame), RATES["day_first_dates"])
    text[picked] = dates.iloc[picked].dt.strftime("%d/%m/%Y").to_numpy(dtype=object)
    return frame.assign(**{column: text}), len(picked)


def _late_october(payments: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, int]:
    """Some October payments reach the warehouse late, in the November file."""
    in_october = np.flatnonzero(
        (payments["payment_date"].dt.year == 2026) & (payments["payment_date"].dt.month == 10)
    )
    picked = in_october[_pick(rng, len(in_october), RATES["late_october_payments"])]
    file_date = payments["_file_date"].copy()
    file_date.iloc[picked] = pd.Timestamp(2026, 11, 1)
    return payments.assign(_file_date=file_date), len(picked)


def _amounts_as_text(
    payments: pd.DataFrame, rng: np.random.Generator
) -> tuple[pd.DataFrame, int, int]:
    """A few amounts as text with commas (12,500.00); a handful zero or negative."""
    amount = payments["amount"].to_numpy()
    text = np.array([f"{value:.2f}" for value in amount], dtype=object)
    order = rng.permutation(len(payments))
    with_commas = order[: round(len(payments) * RATES["text_amounts"])]
    bad = order[len(with_commas): len(with_commas) + round(len(payments) * RATES["bad_amounts"])]
    text[with_commas] = [f"{value:,.2f}" for value in amount[with_commas]]
    text[bad] = np.where(rng.random(len(bad)) < 0.5, "0.00", [f"-{value:.2f}" for value in amount[bad]])
    return payments.assign(amount=text), len(with_commas), len(bad)


def _duplicate_rows(
    frame: pd.DataFrame, key: str, rate: float, rng: np.random.Generator
) -> tuple[pd.DataFrame, int]:
    """Rows extracted twice; each copy sits right after its original."""
    picked = _pick(rng, len(frame), rate)
    doubled = pd.concat([frame, frame.iloc[picked]], ignore_index=True)
    return doubled.sort_values(key, kind="stable", ignore_index=True), len(picked)


def _orphan_customers(
    tickets: pd.DataFrame, customers: pd.DataFrame, rng: np.random.Generator
) -> tuple[pd.DataFrame, int]:
    """A few tickets logged against customer IDs that do not exist."""
    picked = _pick(rng, len(tickets), RATES["orphan_tickets"])
    known = set(customers["customer_id"])
    candidates = [f"C{number:05d}" for number in range(90_000, 100_000)]
    unknown = [candidate for candidate in candidates if candidate not in known]
    values = tickets["customer_id"].to_numpy(dtype=object).copy()
    values[picked] = rng.choice(unknown, size=len(picked))
    return tickets.assign(customer_id=values), len(picked)
