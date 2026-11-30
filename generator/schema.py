"""Exported columns of every raw file, in the order of docs/data_dictionary.md.

The simulation keeps extra working columns (such as an account manager's
hidden skill); only the columns listed here are written to the raw files.
"""

from __future__ import annotations

from dataclasses import dataclass

REFERENCE_FILES: dict[str, tuple[str, ...]] = {
    "geography": ("district_code", "district_name", "province_code", "province_name"),
    "channel_partners": ("partner_id", "partner_name", "district_code", "start_date", "end_date"),
    "account_managers": ("account_manager_id", "account_manager_name", "partner_id", "hire_date"),
    "products": (
        "product_code", "product_name", "product_category", "billing_unit",
        "min_monthly_fee", "max_monthly_fee",
    ),
    "campaigns": (
        "campaign_id", "campaign_name", "product_code", "start_date", "end_date",
        "discount_pct", "offer_description",
    ),
}


@dataclass(frozen=True)
class MonthlyFile:
    date_column: str  # decides the month folder, unless a row carries `_file_date`
    columns: tuple[str, ...]


MONTHLY_FILES: dict[str, MonthlyFile] = {
    "customers": MonthlyFile(
        "customer_since",
        ("customer_id", "customer_name", "segment", "industry", "district",
         "account_manager_id", "customer_since"),
    ),
    "subscriptions": MonthlyFile(
        "start_date",
        ("subscription_id", "customer_id", "product_code", "start_date",
         "contract_months", "monthly_fee", "quantity"),
    ),
    "sales_orders": MonthlyFile(
        "order_date",
        ("order_id", "order_date", "customer_id", "account_manager_id", "product_code",
         "order_type", "subscription_id", "replaces_subscription_id", "contract_months",
         "monthly_fee", "quantity", "campaign_id"),
    ),
    "targets": MonthlyFile(
        "target_month",
        ("target_month", "account_manager_id", "product_code", "target_units", "target_mrr"),
    ),
    "invoices": MonthlyFile(
        "invoice_date",
        ("invoice_id", "subscription_id", "customer_id", "product_code",
         "invoice_date", "due_date", "amount"),
    ),
    "payments": MonthlyFile(
        "payment_date",
        ("payment_id", "invoice_id", "customer_id", "payment_date", "amount", "payment_method"),
    ),
    "disconnections": MonthlyFile(
        "disconnection_date",
        ("disconnection_id", "subscription_id", "customer_id", "product_code",
         "disconnection_date", "reason"),
    ),
    "support_tickets": MonthlyFile(
        "opened_date",
        ("ticket_id", "customer_id", "subscription_id", "product_code", "opened_date",
         "category", "priority", "resolved_date"),
    ),
}
