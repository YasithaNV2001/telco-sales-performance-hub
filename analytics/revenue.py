"""Explain revenue changes: what made up each month's change, and where it happened.

Revenue is the amount invoiced. Every live subscription is billed on the 1st of
each month, in advance, so a month's change splits exactly into:

- new_sales      subscriptions billed for the first time, from a new order
- upgrades_in    first bills of fibre lines that replaced a wireless line
- upgrades_out   last month's bills of the wireless lines those upgrades replaced
- lost           last month's bills of subscriptions that were disconnected
- price_change   change in the bill of subscriptions billed in both months
"""

from __future__ import annotations

import pandas as pd

HIERARCHY = ["province_name", "district_name", "partner_name", "product_code"]
BRIDGE_PARTS = ["new_sales", "upgrades_in", "upgrades_out", "lost", "price_change"]


def add_sales_hierarchy(frame: pd.DataFrame, managers: pd.DataFrame) -> pd.DataFrame:
    """Add province, district and partner through the account manager, as the KPI views do."""
    columns = ["account_manager_id", "province_name", "district_name", "partner_name"]
    return frame.merge(managers[columns], on="account_manager_id", how="left", validate="many_to_one")


def revenue_bridge(invoices: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    """One row per month: each part of the change from the month before, and the total."""
    bills = invoices.pivot_table(index="subscription_id", columns="invoice_date", values="amount",
                                 aggfunc="sum", fill_value=0.0)
    upgrades = orders.loc[orders["order_type"].eq("Upgrade")]
    is_upgrade = bills.index.isin(upgrades["subscription_id"])
    was_replaced = bills.index.isin(upgrades["replaces_subscription_id"].dropna())

    rows = {}
    for before, month in zip(bills.columns[:-1], bills.columns[1:]):
        old, new = bills[before], bills[month]
        started, ended, kept = (old == 0) & (new > 0), (old > 0) & (new == 0), (old > 0) & (new > 0)
        rows[month] = {
            "new_sales": new[started & ~is_upgrade].sum(),
            "upgrades_in": new[started & is_upgrade].sum(),
            "upgrades_out": -old[ended & was_replaced].sum(),
            "lost": -old[ended & ~was_replaced].sum(),
            "price_change": (new - old)[kept].sum(),
            "total": (new - old).sum(),
        }
    bridge = pd.DataFrame.from_dict(rows, orient="index")
    bridge.index.name = "month"
    return bridge


def period_change(invoices: pd.DataFrame, current: tuple[str, str], previous: tuple[str, str],
                  levels: list[str]) -> pd.Series:
    """Change in average monthly revenue between two periods (first and last month, inclusive)."""
    def monthly_average(period: tuple[str, str]) -> pd.Series:
        rows = invoices[invoices["invoice_date"].between(*period)]
        months = rows["invoice_date"].nunique()
        return rows.groupby(levels)["amount"].sum() / months

    now, before = monthly_average(current), monthly_average(previous)
    return now.sub(before, fill_value=0).rename("change")


def largest_falls(invoices: pd.DataFrame, current: tuple[str, str], previous: tuple[str, str],
                  levels: list[str] = HIERARCHY, top: int = 10) -> pd.DataFrame:
    """The lowest-level units whose revenue fell most, with the change of every parent around them.

    Works bottom-up on purpose: following the largest fall from the top down
    misses a falling product inside a district or province that grew overall.
    """
    falls = period_change(invoices, current, previous, levels).nsmallest(top).reset_index()
    for depth, level in enumerate(levels[:-1], start=1):
        parent = period_change(invoices, current, previous, levels[:depth]).rename(f"{level}_change")
        falls = falls.join(parent, on=levels[:depth])
    return falls
