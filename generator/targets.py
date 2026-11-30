"""Monthly sales targets for every account manager and product.

The commercial plan spreads each product's average monthly order volume over
the months by seasonality and growth, then splits it across account managers
by the size of their territory. Targets ignore individual skill, so strong
sellers beat them and weak sellers miss them.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from generator import config
from generator.reference import Reference
from generator.simulate import PRODUCT_CODES, simulation_months


def build_targets(
    reference: Reference, sales_orders: pd.DataFrame, opening_subscriptions: pd.DataFrame
) -> pd.DataFrame:
    months = simulation_months()
    demand = np.array([month.demand for month in months])

    # Company plan per product and month: average volume shaped by demand.
    orders_per_product = (
        sales_orders["product_code"].value_counts().reindex(PRODUCT_CODES, fill_value=0).to_numpy()
    )
    planned = orders_per_product[:, None] * demand[None, :] / demand.sum()  # products x months

    # Territory share: each district's weight, split evenly between its account managers.
    managers = reference.account_managers.merge(
        reference.channel_partners[["partner_id", "district_code"]], on="partner_id"
    )
    weight = {d.code: d.weight for d in config.DISTRICTS}
    per_district = managers.groupby("district_code")["account_manager_id"].transform("count")
    share = managers["district_code"].map(weight).to_numpy() / per_district.to_numpy()
    share = share / share.sum()

    # Target value per order: the average monthly revenue of existing subscriptions.
    existing = opening_subscriptions.assign(
        mrr=opening_subscriptions["monthly_fee"] * opening_subscriptions["quantity"]
    )
    mrr_per_order = existing.groupby("product_code")["mrr"].mean().reindex(PRODUCT_CODES).to_numpy()

    month_index, manager_index, product_index = np.meshgrid(
        np.arange(len(months)), np.arange(len(managers)), np.arange(len(PRODUCT_CODES)),
        indexing="ij",
    )
    month_index, manager_index, product_index = (
        month_index.ravel(), manager_index.ravel(), product_index.ravel()
    )
    units = np.maximum(
        1,
        np.rint(config.TARGET_STRETCH * planned[product_index, month_index] * share[manager_index]),
    ).astype(int)

    return pd.DataFrame(
        {
            "target_month": pd.to_datetime([months[i].start for i in month_index]),
            "account_manager_id": managers["account_manager_id"].to_numpy()[manager_index],
            "product_code": np.array(PRODUCT_CODES)[product_index],
            "target_units": units,
            "target_mrr": np.round(units * mrr_per_order[product_index], 2),
        }
    ).sort_values(["target_month", "account_manager_id", "product_code"], ignore_index=True)
