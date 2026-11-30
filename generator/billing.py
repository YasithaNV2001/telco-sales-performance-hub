"""Invoices for every active subscription each month, and the payments against them."""

from __future__ import annotations

import numpy as np
import pandas as pd

from generator import config
from generator.common import format_ids, stream, weighted_choice
from generator.pricing import price_index
from generator.simulate import DATA_END, simulation_months


def build_invoices(subscriptions: pd.DataFrame) -> pd.DataFrame:
    """One invoice per subscription active on the 1st of each month, billed in advance."""
    parts = []
    for month in simulation_months():
        day = month.start
        active = (subscriptions["start_date"] <= day) & (
            subscriptions["end_date"].isna() | (subscriptions["end_date"] > day)
        )
        billed = subscriptions.loc[active]
        products = billed["product_code"].to_numpy()
        # Fees follow price revisions made after the subscription started.
        rise = price_index(products, np.full(len(billed), day.to_datetime64())) / price_index(
            products, billed["start_date"].to_numpy()
        )
        unit_fee = np.round(billed["monthly_fee"].to_numpy() * rise, 2)
        parts.append(
            pd.DataFrame(
                {
                    "subscription_id": billed["subscription_id"].to_numpy(),
                    "customer_id": billed["customer_id"].to_numpy(),
                    "product_code": products,
                    "invoice_date": day,
                    "due_date": day + pd.Timedelta(days=config.PAYMENT_TERMS_DAYS),
                    "amount": np.round(unit_fee * billed["quantity"].to_numpy(), 2),
                }
            )
        )
    invoices = pd.concat(parts, ignore_index=True)
    invoices.insert(0, "invoice_id", format_ids("INV", 1, len(invoices), width=7))
    return invoices


def build_payments(invoices: pd.DataFrame, customers: pd.DataFrame) -> pd.DataFrame:
    """Payments that arrived by the end of the data, one per paid invoice."""
    rng = stream("payments")
    habits = _payment_habits(customers, rng).loc[invoices["customer_id"].to_numpy()]
    payer = habits["payer_type"].to_numpy()
    method = habits["payment_method"].to_numpy()

    fastest = _per_payer(payer, "fastest_days")
    slowest = _per_payer(payer, "slowest_days")
    never_pays = _per_payer(payer, "never_pays")

    pays = rng.random(len(invoices)) >= never_pays
    delay = rng.integers(fastest, slowest + 1) + np.where(method == "Cheque", config.CHEQUE_EXTRA_DAYS, 0)
    delay += _slowdown_delay(invoices, customers, rng)
    paid_on = invoices["invoice_date"].to_numpy() + delay.astype("timedelta64[D]")
    received = pays & (paid_on <= DATA_END.to_datetime64())

    payments = pd.DataFrame(
        {
            "invoice_id": invoices["invoice_id"].to_numpy()[received],
            "customer_id": invoices["customer_id"].to_numpy()[received],
            "payment_date": pd.to_datetime(paid_on[received]),
            "amount": invoices["amount"].to_numpy()[received],
            "payment_method": method[received],
        }
    ).sort_values(["payment_date", "invoice_id"], kind="stable", ignore_index=True)
    payments.insert(0, "payment_id", format_ids("PAY", 1, len(payments), width=7))
    return payments


def _slowdown_delay(
    invoices: pd.DataFrame, customers: pd.DataFrame, rng: np.random.Generator
) -> np.ndarray:
    """Planted event 3: extra days for some invoices in the slowed-down province."""
    slowdown = config.COLLECTION_SLOWDOWN
    province = {d.code: d.province_code for d in config.DISTRICTS}
    customer_province = customers.set_index("customer_id")["district_code"].map(province)
    in_province = (
        customer_province.loc[invoices["customer_id"].to_numpy()].to_numpy() == slowdown.province_code
    )
    invoice_day = invoices["invoice_date"]
    in_period = (
        (invoice_day >= pd.Timestamp(slowdown.first_invoice_month))
        & (invoice_day <= pd.Timestamp(slowdown.last_invoice_month))
    ).to_numpy()
    slips = in_province & in_period & (rng.random(len(invoices)) < slowdown.slip_share)
    fewest, most = slowdown.extra_days
    return np.where(slips, rng.integers(fewest, most + 1, size=len(invoices)), 0)


def _payment_habits(customers: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Each customer has a steady payer type and payment method."""
    segment = customers["segment"].to_numpy()
    payer_type = np.empty(len(customers), dtype=object)
    method = np.empty(len(customers), dtype=object)
    for segment_name in config.SEGMENT_SHARES:
        selected = segment == segment_name
        payer_type[selected] = weighted_choice(rng, config.PAYER_MIX[segment_name], int(selected.sum()))
        method[selected] = weighted_choice(
            rng, config.PAYMENT_METHOD_MIX[segment_name], int(selected.sum())
        )
    return pd.DataFrame(
        {"payer_type": payer_type, "payment_method": method},
        index=customers["customer_id"].to_numpy(),
    )


def _per_payer(payer_types: np.ndarray, attribute: str) -> np.ndarray:
    values = {name: getattr(behaviour, attribute) for name, behaviour in config.PAYER_BEHAVIOUR.items()}
    return pd.Series(payer_types, dtype=object).map(values).to_numpy()
