"""Customers and their subscriptions.

The same factories build the opening position (accounts that existed before
the simulated window) and, later, the customers and subscriptions added
each month.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta

import numpy as np
import pandas as pd

from generator import config, names
from generator.common import format_ids, random_dates, stream, weighted_choice
from generator.reference import Reference


def build_customers(
    reference: Reference,
    join_dates: np.ndarray,
    first_number: int,
    rng: np.random.Generator,
    district_weights: Mapping[str, float] | None = None,
    manager_weights: Mapping[str, float] | None = None,
) -> pd.DataFrame:
    """Create one customer per join date, numbered from `first_number`.

    By default districts follow their configured weights and account managers
    in a district are equally likely. The monthly simulation passes its own
    weights so that stronger sellers win more of the new customers.
    """
    count = len(join_dates)
    segments = weighted_choice(rng, config.SEGMENT_SHARES, count)
    industries = weighted_choice(rng, config.INDUSTRY_SHARES, count)
    if district_weights is None:
        district_weights = {d.code: d.weight for d in config.DISTRICTS}
    district_codes = weighted_choice(rng, district_weights, count)
    district_names = reference.geography.set_index("district_code")["district_name"]

    return pd.DataFrame(
        {
            "customer_id": format_ids("C", first_number, count, width=5),
            "customer_name": _business_names(industries, segments, rng),
            "segment": segments,
            "industry": industries,
            "district_code": district_codes,  # working column; files carry the name
            "district": district_names.loc[district_codes].to_numpy(),
            "account_manager_id": _assign_account_managers(
                district_codes, reference.account_managers_by_district(), rng, manager_weights
            ),
            "customer_since": pd.to_datetime(join_dates),
        }
    )


def draw_subscription_terms(
    product_codes: np.ndarray, segments: np.ndarray, rng: np.random.Generator
) -> pd.DataFrame:
    """Contract length, monthly fee and quantity for new subscriptions.

    Bigger segments sign longer contracts, buy pricier plans and, for
    Corporate Mobile, more connections.
    """
    count = len(product_codes)
    contract_months = np.zeros(count, dtype=int)
    monthly_fee = np.zeros(count, dtype=float)
    quantity = np.ones(count, dtype=int)

    for segment in config.SEGMENT_SHARES:
        in_segment = segments == segment
        contract_months[in_segment] = weighted_choice(
            rng, config.CONTRACT_MIX[segment], int(in_segment.sum())
        )
        for product in config.PRODUCTS:
            selected = in_segment & (product_codes == product.code)
            weights = _tier_weights(len(product.fee_tiers), config.SEGMENT_PRICE_TILT[segment])
            monthly_fee[selected] = rng.choice(product.fee_tiers, size=int(selected.sum()), p=weights)

        mobile = in_segment & (product_codes == "CMOB")
        fewest, most = config.MOBILE_CONNECTIONS[segment]
        log_draw = rng.uniform(np.log(fewest), np.log(most), size=int(mobile.sum()))
        quantity[mobile] = np.rint(np.exp(log_draw)).astype(int)

    return pd.DataFrame(
        {"contract_months": contract_months, "monthly_fee": monthly_fee, "quantity": quantity}
    )


def build_opening_position(reference: Reference) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Customers and active subscriptions that existed before the window starts."""
    rng = stream("opening_position")
    last_day = config.START_MONTH - timedelta(days=1)
    join_dates = np.sort(
        _recent_weighted_dates(rng, config.HISTORY_START, last_day, config.OPENING_CUSTOMERS)
    )
    customers = build_customers(reference, join_dates, first_number=1, rng=rng)
    return customers, _opening_subscriptions(customers, rng)


def _opening_subscriptions(customers: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    count = len(customers)
    segments = customers["segment"].to_numpy()

    def chance(key: str) -> np.ndarray:
        return np.array([config.OPENING_HOLDINGS[segment][key] for segment in segments])

    has_broadband = rng.random(count) < chance("broadband")
    on_fibre = rng.random(count) < chance("fibre_share")
    has_tv = rng.random(count) < chance("BTV")
    has_mobile = rng.random(count) < chance("CMOB")
    has_broadband |= ~(has_broadband | has_tv | has_mobile)  # every account holds something

    since = customers["customer_since"].to_numpy().astype("datetime64[D]")
    last_day = np.datetime64(config.START_MONTH, "D") - 1
    holdings = pd.concat(
        [
            # Broadband is the first product, active from the day the account opened.
            _holding_rows(customers, has_broadband, np.where(on_fibre, "BFIB", "BWBB"), since),
            # TV and mobile were added some time between opening and the window start.
            _holding_rows(customers, has_tv, "BTV", random_dates(rng, since, last_day, count)),
            _holding_rows(customers, has_mobile, "CMOB", random_dates(rng, since, last_day, count)),
        ],
        ignore_index=True,
    ).sort_values(["start_date", "customer_id", "product_code"], kind="stable", ignore_index=True)

    terms = draw_subscription_terms(
        holdings["product_code"].to_numpy(), holdings["segment"].to_numpy(), rng
    )
    subscriptions = pd.concat([holdings, terms], axis=1)
    subscriptions.insert(0, "subscription_id", format_ids("S", 1, len(subscriptions), width=6))
    return subscriptions


def _holding_rows(
    customers: pd.DataFrame,
    selected: np.ndarray,
    product_code: str | np.ndarray,
    start_dates: np.ndarray,
) -> pd.DataFrame:
    """One subscription row per selected customer.

    `product_code` and `start_dates` cover every customer; only the selected ones are kept.
    """
    return pd.DataFrame(
        {
            "customer_id": customers["customer_id"].to_numpy()[selected],
            "segment": customers["segment"].to_numpy()[selected],
            "product_code": np.broadcast_to(product_code, selected.shape)[selected],
            "start_date": pd.to_datetime(start_dates[selected]),
        }
    )


def _assign_account_managers(
    district_codes: np.ndarray,
    managers_by_district: dict[str, np.ndarray],
    rng: np.random.Generator,
    manager_weights: Mapping[str, float] | None = None,
) -> np.ndarray:
    """Give each customer an account manager who covers their district."""
    assigned = np.empty(len(district_codes), dtype=object)
    for code, manager_ids in managers_by_district.items():
        in_district = district_codes == code
        chances = None
        if manager_weights is not None:
            weights = np.array([manager_weights[manager] for manager in manager_ids], dtype=float)
            chances = weights / weights.sum()
        assigned[in_district] = rng.choice(manager_ids, size=int(in_district.sum()), p=chances)
    return assigned


def _business_names(
    industries: np.ndarray, segments: np.ndarray, rng: np.random.Generator
) -> np.ndarray:
    count = len(industries)
    prefixes = rng.choice(names.BUSINESS_PREFIXES, size=count)
    nouns = np.empty(count, dtype=object)
    for industry, words in names.INDUSTRY_NOUNS.items():
        in_industry = industries == industry
        nouns[in_industry] = rng.choice(words, size=int(in_industry.sum()))

    corporate_suffix = rng.choice([" (Pvt) Ltd", " PLC"], size=count, p=[0.6, 0.4])
    suffixes = np.select(
        [segments == "Micro", segments == "SME"], ["", " (Pvt) Ltd"], default=corporate_suffix
    )
    return np.array([f"{p} {n}{s}" for p, n, s in zip(prefixes, nouns, suffixes)])


def _tier_weights(tier_count: int, tilt: float) -> np.ndarray:
    weights = np.exp(tilt * np.arange(tier_count))
    return weights / weights.sum()


def _recent_weighted_dates(
    rng: np.random.Generator, start: object, end: object, size: int
) -> np.ndarray:
    """Random dates between `start` and `end`, more of them recent (the base grew over time)."""
    start_day = np.datetime64(start, "D")
    span = (np.datetime64(end, "D") - start_day).astype(np.int64) + 1
    return start_day + (np.sqrt(rng.random(size)) * span).astype(np.int64)
