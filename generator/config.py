"""Settings for the simulated NexaTel Lanka dataset.

Every number that shapes the data lives here, so the data can be tuned
without touching the simulation code. Money is in Sri Lankan rupees (LKR).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

# ---------------------------------------------------------------------------
# Reproducibility and output
# ---------------------------------------------------------------------------

SEED = 20_261_130
PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"

# ---------------------------------------------------------------------------
# Time window
# ---------------------------------------------------------------------------

START_MONTH = date(2024, 12, 1)  # first simulated month
END_MONTH = date(2026, 11, 1)  # last simulated month, inclusive
HISTORY_START = date(2016, 1, 1)  # earliest account in the opening position

# ---------------------------------------------------------------------------
# Geography and sales hierarchy
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class District:
    code: str
    name: str
    province_code: str
    province_name: str
    weight: float  # relative share of business customers
    partners: int  # channel partners covering the district


DISTRICTS: tuple[District, ...] = (
    District("CMB", "Colombo", "WP", "Western", 30.0, 3),
    District("GMP", "Gampaha", "WP", "Western", 12.0, 2),
    District("KLT", "Kalutara", "WP", "Western", 5.0, 1),
    District("KDY", "Kandy", "CP", "Central", 7.0, 2),
    District("MTL", "Matale", "CP", "Central", 1.5, 1),
    District("NEL", "Nuwara Eliya", "CP", "Central", 1.5, 1),
    District("GLL", "Galle", "SP", "Southern", 5.0, 2),
    District("MTR", "Matara", "SP", "Southern", 3.0, 1),
    District("HBT", "Hambantota", "SP", "Southern", 1.5, 1),
    District("JFN", "Jaffna", "NP", "Northern", 3.0, 1),
    District("KLN", "Kilinochchi", "NP", "Northern", 0.5, 1),
    District("MNR", "Mannar", "NP", "Northern", 0.5, 1),
    District("VVN", "Vavuniya", "NP", "Northern", 1.0, 1),
    District("MLV", "Mullaitivu", "NP", "Northern", 0.5, 1),
    District("BTC", "Batticaloa", "EP", "Eastern", 2.0, 1),
    District("AMP", "Ampara", "EP", "Eastern", 2.0, 1),
    District("TRC", "Trincomalee", "EP", "Eastern", 2.0, 1),
    District("KRN", "Kurunegala", "NWP", "North Western", 6.0, 1),
    District("PTM", "Puttalam", "NWP", "North Western", 2.5, 1),
    District("ANP", "Anuradhapura", "NCP", "North Central", 2.5, 1),
    District("PLN", "Polonnaruwa", "NCP", "North Central", 1.0, 1),
    District("BDL", "Badulla", "UP", "Uva", 2.0, 1),
    District("MNG", "Monaragala", "UP", "Uva", 1.0, 1),
    District("RTP", "Ratnapura", "SGP", "Sabaragamuwa", 2.5, 1),
    District("KGL", "Kegalle", "SGP", "Sabaragamuwa", 2.0, 1),
)

N_ACCOUNT_MANAGERS = 60
PARTNER_START_RANGE = (date(2012, 1, 1), date(2022, 12, 31))
AM_HIRE_RANGE = (date(2015, 1, 1), date(2024, 6, 30))

# Sales skill is a hidden multiplier on each account manager's sales.
# A log-normal spread of 0.30 lets the strongest sell about twice the typical.
AM_SKILL_SPREAD = 0.30
WEAK_ACCOUNT_MANAGERS = 4  # consistently weak performers
WEAK_SKILL = 0.5

# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------

OPENING_CUSTOMERS = 11_000  # accounts that existed before START_MONTH

SEGMENT_SHARES = {"Micro": 0.50, "SME": 0.38, "Corporate": 0.12}

INDUSTRY_SHARES = {
    "Retail": 0.22,
    "Hospitality": 0.12,
    "Manufacturing": 0.11,
    "Healthcare": 0.07,
    "Education": 0.07,
    "Financial services": 0.07,
    "Logistics": 0.08,
    "Professional services": 0.12,
    "Construction": 0.08,
    "Agriculture": 0.06,
}

# ---------------------------------------------------------------------------
# Products and pricing
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Product:
    code: str
    name: str
    category: str
    billing_unit: str
    fee_tiers: tuple[int, ...]  # monthly plan prices per unit, cheapest first


PRODUCTS: tuple[Product, ...] = (
    Product("BFIB", "Business Fibre", "Broadband", "Line", (8_000, 12_500, 18_000, 25_000, 40_000)),
    Product("BWBB", "Business Wireless Broadband", "Broadband", "Line", (4_000, 6_500, 9_500, 15_000)),
    Product("BTV", "Business TV", "TV", "Line", (2_500, 4_500, 8_000)),
    Product("CMOB", "Corporate Mobile", "Mobile", "Connection", (1_500, 2_500, 3_500, 5_000)),
)

# Which price tier a segment tends to buy: negative favours cheap tiers,
# positive favours expensive ones (weights grow by exp(tilt) per tier).
SEGMENT_PRICE_TILT = {"Micro": -1.0, "SME": -0.3, "Corporate": 0.6}

# Corporate Mobile connections per account: (fewest, most), drawn log-uniformly.
MOBILE_CONNECTIONS = {"Micro": (1, 5), "SME": (3, 25), "Corporate": (15, 150)}

# Contract length mix in months (0 = month-to-month).
CONTRACT_MIX = {
    "Micro": {0: 0.55, 12: 0.30, 24: 0.15},
    "SME": {0: 0.35, 12: 0.40, 24: 0.25},
    "Corporate": {0: 0.15, 12: 0.40, 24: 0.45},
}

# Opening position: chance an existing account holds each product.
# `fibre_share` is the chance that a broadband account is on fibre, not wireless.
OPENING_HOLDINGS = {
    "Micro": {"broadband": 0.92, "fibre_share": 0.30, "BTV": 0.30, "CMOB": 0.35},
    "SME": {"broadband": 0.95, "fibre_share": 0.55, "BTV": 0.40, "CMOB": 0.60},
    "Corporate": {"broadband": 0.97, "fibre_share": 0.85, "BTV": 0.45, "CMOB": 0.85},
}

# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Campaign:
    campaign_id: str
    name: str
    product_code: str
    start: date
    end: date
    discount_pct: int
    description: str


CAMPAIGNS: tuple[Campaign, ...] = (
    Campaign(
        "CMP01", "Mobile Fleet Offer", "CMOB", date(2025, 5, 1), date(2025, 6, 30), 10,
        "10% off the per-connection fee for new mobile fleets",
    ),
    Campaign(
        "CMP02", "Business TV Season", "BTV", date(2025, 11, 1), date(2025, 12, 31), 15,
        "15% off the monthly fee for new Business TV lines",
    ),
    Campaign(
        "CMP03", "Fibre Upgrade", "BFIB", date(2026, 9, 1), date(2026, 10, 31), 20,
        "20% off Business Fibre for new lines and upgrades from wireless broadband",
    ),
)
