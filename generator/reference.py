"""Reference tables: geography, channel partners, account managers, products and campaigns."""

from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np
import pandas as pd

from generator import config, names
from generator.common import random_dates, stream


@dataclass(frozen=True)
class Reference:
    """All reference tables, as produced once per run."""

    geography: pd.DataFrame
    channel_partners: pd.DataFrame
    account_managers: pd.DataFrame  # includes the hidden `skill` column
    products: pd.DataFrame
    campaigns: pd.DataFrame

    def tables(self) -> dict[str, pd.DataFrame]:
        return {field.name: getattr(self, field.name) for field in fields(self)}

    def account_managers_by_district(self) -> dict[str, np.ndarray]:
        """Account manager IDs grouped by the district their partner covers."""
        located = self.account_managers.merge(
            self.channel_partners[["partner_id", "district_code"]], on="partner_id"
        )
        return {
            code: group["account_manager_id"].to_numpy()
            for code, group in located.groupby("district_code", sort=True)
        }


def build_reference() -> Reference:
    rng = stream("reference")
    partners = _channel_partners(rng)
    return Reference(
        geography=_geography(),
        channel_partners=partners,
        account_managers=_account_managers(partners, rng),
        products=_products(),
        campaigns=_campaigns(),
    )


def _geography() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "district_code": [d.code for d in config.DISTRICTS],
            "district_name": [d.name for d in config.DISTRICTS],
            "province_code": [d.province_code for d in config.DISTRICTS],
            "province_name": [d.province_name for d in config.DISTRICTS],
        }
    )


def _channel_partners(rng: np.random.Generator) -> pd.DataFrame:
    district_codes = [d.code for d in config.DISTRICTS for _ in range(d.partners)]
    count = len(district_codes)
    if count > len(names.PARTNER_NAME_STEMS):
        raise ValueError("Not enough partner name stems for the configured partners.")

    stems = rng.permutation(np.array(names.PARTNER_NAME_STEMS))[:count]
    kinds = rng.choice(names.PARTNER_NAME_TYPES, size=count)
    first_start, last_start = config.PARTNER_START_RANGE
    partners = pd.DataFrame(
        {
            "partner_id": [f"P{number:02d}" for number in range(1, count + 1)],
            "partner_name": [f"{stem} {kind} (Pvt) Ltd" for stem, kind in zip(stems, kinds)],
            "district_code": district_codes,
            "start_date": pd.to_datetime(random_dates(rng, first_start, last_start, count)),
            "end_date": pd.Series(pd.NaT, index=range(count), dtype="datetime64[s]"),
        }
    )
    # Planted event 1: the partner in the exit district ends its partnership.
    leaving = partners.index[partners["district_code"] == config.PARTNER_EXIT.district_code][:1]
    partners.loc[leaving, "end_date"] = pd.Timestamp(config.PARTNER_EXIT.last_day)
    return partners


def _account_managers(partners: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    # Busier partners get more account managers: size = district weight / partners there.
    weight = {d.code: d.weight / d.partners for d in config.DISTRICTS}
    sizes = partners["district_code"].map(weight).to_numpy()
    counts = _allocate(config.N_ACCOUNT_MANAGERS, sizes)
    partner_ids = np.repeat(partners["partner_id"].to_numpy(), counts)
    partner_starts = np.repeat(partners["start_date"].to_numpy(), counts)
    count = len(partner_ids)

    # Unique names: draw distinct (first, last) combinations.
    combos = rng.choice(len(names.FIRST_NAMES) * len(names.LAST_NAMES), size=count, replace=False)
    first = np.array(names.FIRST_NAMES)[combos // len(names.LAST_NAMES)]
    last = np.array(names.LAST_NAMES)[combos % len(names.LAST_NAMES)]

    # Nobody is hired before their partner started working with NexaTel Lanka.
    earliest_hire = np.maximum(partner_starts, np.datetime64(config.AM_HIRE_RANGE[0]))
    hire_dates = random_dates(rng, earliest_hire, config.AM_HIRE_RANGE[1], count)

    skill = rng.lognormal(mean=0.0, sigma=config.AM_SKILL_SPREAD, size=count)
    skill[rng.choice(count, size=config.WEAK_ACCOUNT_MANAGERS, replace=False)] = config.WEAK_SKILL

    return pd.DataFrame(
        {
            "account_manager_id": [f"AM{number:02d}" for number in range(1, count + 1)],
            "account_manager_name": [f"{f} {l}" for f, l in zip(first, last)],
            "partner_id": partner_ids,
            "hire_date": pd.to_datetime(hire_dates),
            "skill": skill,
        }
    )


def _allocate(total: int, sizes: np.ndarray) -> np.ndarray:
    """Split `total` into whole numbers proportional to `sizes`, at least 1 each.

    Uses the largest-remainder method, so the parts always add up to `total`.
    """
    counts = np.ones(len(sizes), dtype=int)
    quotas = sizes / sizes.sum() * (total - len(sizes))
    counts += np.floor(quotas).astype(int)
    leftover = total - counts.sum()
    by_remainder = np.argsort(-(quotas - np.floor(quotas)), kind="stable")
    counts[by_remainder[:leftover]] += 1
    return counts


def _products() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "product_code": [p.code for p in config.PRODUCTS],
            "product_name": [p.name for p in config.PRODUCTS],
            "product_category": [p.category for p in config.PRODUCTS],
            "billing_unit": [p.billing_unit for p in config.PRODUCTS],
            "min_monthly_fee": [float(min(p.fee_tiers)) for p in config.PRODUCTS],
            "max_monthly_fee": [float(max(p.fee_tiers)) for p in config.PRODUCTS],
        }
    )


def _campaigns() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "campaign_id": [c.campaign_id for c in config.CAMPAIGNS],
            "campaign_name": [c.name for c in config.CAMPAIGNS],
            "product_code": [c.product_code for c in config.CAMPAIGNS],
            "start_date": pd.to_datetime([c.start for c in config.CAMPAIGNS]),
            "end_date": pd.to_datetime([c.end for c in config.CAMPAIGNS]),
            "discount_pct": [c.discount_pct for c in config.CAMPAIGNS],
            "offer_description": [c.description for c in config.CAMPAIGNS],
        }
    )
