"""Consistency checks on the clean simulated data, run before any file is written.

If a change to the simulation breaks a key, a link between tables or the
order of dates, the run stops here instead of writing bad files.
"""

from __future__ import annotations

from collections.abc import Mapping

import pandas as pd

PRIMARY_KEYS = {
    "geography": ["district_code"],
    "channel_partners": ["partner_id"],
    "account_managers": ["account_manager_id"],
    "products": ["product_code"],
    "campaigns": ["campaign_id"],
    "customers": ["customer_id"],
    "subscriptions": ["subscription_id"],
    "sales_orders": ["order_id"],
    "targets": ["target_month", "account_manager_id", "product_code"],
    "invoices": ["invoice_id"],
    "payments": ["payment_id"],
    "disconnections": ["disconnection_id"],
    "support_tickets": ["ticket_id"],
}

# (child table, child column, parent table, parent column)
FOREIGN_KEYS = [
    ("channel_partners", "district_code", "geography", "district_code"),
    ("account_managers", "partner_id", "channel_partners", "partner_id"),
    ("customers", "account_manager_id", "account_managers", "account_manager_id"),
    ("subscriptions", "customer_id", "customers", "customer_id"),
    ("subscriptions", "product_code", "products", "product_code"),
    ("sales_orders", "subscription_id", "subscriptions", "subscription_id"),
    ("sales_orders", "customer_id", "customers", "customer_id"),
    ("sales_orders", "account_manager_id", "account_managers", "account_manager_id"),
    ("targets", "account_manager_id", "account_managers", "account_manager_id"),
    ("invoices", "subscription_id", "subscriptions", "subscription_id"),
    ("payments", "invoice_id", "invoices", "invoice_id"),
    ("disconnections", "subscription_id", "subscriptions", "subscription_id"),
    ("support_tickets", "subscription_id", "subscriptions", "subscription_id"),
]


def validate(tables: Mapping[str, pd.DataFrame]) -> None:
    """Raise ValueError listing every problem found."""
    problems: list[str] = []

    for table, key in PRIMARY_KEYS.items():
        duplicated = int(tables[table].duplicated(subset=key).sum())
        if duplicated:
            problems.append(f"{table}: {duplicated} duplicate keys on {key}")

    for child, column, parent, parent_column in FOREIGN_KEYS:
        missing = ~tables[child][column].isin(tables[parent][parent_column])
        if missing.any():
            problems.append(f"{child}.{column}: {int(missing.sum())} values not in {parent}")

    subscriptions = tables["subscriptions"].set_index("subscription_id")
    invoices = tables["invoices"].set_index("invoice_id")
    orders = tables["sales_orders"]
    date_rules = [
        (
            "payments before their invoice",
            tables["payments"]["payment_date"].to_numpy()
            < invoices.loc[tables["payments"]["invoice_id"], "invoice_date"].to_numpy(),
        ),
        (
            "disconnections before the subscription started",
            tables["disconnections"]["disconnection_date"].to_numpy()
            < subscriptions.loc[tables["disconnections"]["subscription_id"], "start_date"].to_numpy(),
        ),
        (
            "tickets before the subscription started",
            tables["support_tickets"]["opened_date"].to_numpy()
            < subscriptions.loc[tables["support_tickets"]["subscription_id"], "start_date"].to_numpy(),
        ),
        (
            "orders not on their subscription's start date",
            orders["order_date"].to_numpy()
            != subscriptions.loc[orders["subscription_id"], "start_date"].to_numpy(),
        ),
    ]
    for description, broken in date_rules:
        if broken.any():
            problems.append(f"{int(broken.sum())} {description}")

    disconnected_twice = int(tables["disconnections"]["subscription_id"].duplicated().sum())
    if disconnected_twice:
        problems.append(f"{disconnected_twice} subscriptions disconnected more than once")

    if problems:
        raise ValueError("Simulated data failed validation:\n  " + "\n  ".join(problems))
