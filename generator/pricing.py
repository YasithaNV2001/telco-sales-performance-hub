"""Fee rules: price revisions and campaign discounts and lifts."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from generator import config

DISCOUNT_PCT = {c.campaign_id: c.discount_pct for c in config.CAMPAIGNS}


def price_index(product_codes: np.ndarray, dates: Any) -> np.ndarray:
    """How far each product's prices have risen by each date (1.0 = no revision yet)."""
    days = np.asarray(dates, dtype="datetime64[D]")
    index = np.ones(len(product_codes))
    for revision in config.PRICE_REVISIONS:
        in_force = days >= np.datetime64(revision.effective, "D")
        for code, rise in revision.increases.items():
            index[in_force & (product_codes == code)] *= 1 + rise
    return index


def campaign_for(product_codes: np.ndarray, dates: Any, order_type: str) -> np.ndarray:
    """Campaign ID that applies to each sale, or an empty string when none does."""
    days = np.asarray(dates, dtype="datetime64[D]")
    applied = np.full(len(product_codes), "", dtype=object)
    for campaign in config.CAMPAIGNS:
        if order_type == "Upgrade" and not campaign.includes_upgrades:
            continue
        running = (days >= np.datetime64(campaign.start, "D")) & (days <= np.datetime64(campaign.end, "D"))
        applied[running & (product_codes == campaign.product_code)] = campaign.campaign_id
    return applied


def discounted_fees(fees: np.ndarray, campaign_ids: np.ndarray) -> np.ndarray:
    """Apply each sale's campaign discount and round to whole cents."""
    discount = pd.Series(campaign_ids).map(DISCOUNT_PCT).fillna(0).to_numpy(dtype=float)
    return np.round(fees * (1 - discount / 100), 2)


def campaign_lift(product_code: str, month_start: pd.Timestamp, upgrades: bool = False) -> float:
    """Sales lift for a product in a month when one of its campaigns is running."""
    lifts = config.CAMPAIGN_UPGRADE_LIFT if upgrades else config.CAMPAIGN_SALES_LIFT
    for campaign in config.CAMPAIGNS:
        if campaign.product_code == product_code and campaign.start <= month_start.date() <= campaign.end:
            return lifts.get(campaign.campaign_id, 1.0)
    return 1.0
