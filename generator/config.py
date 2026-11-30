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

# Chosen from 8 candidate seeds as the one whose realised data sits closest to
# the designed averages (about 8% sales growth, about 30% campaign lift).
SEED = 2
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
    includes_upgrades: bool = False  # whether upgrade orders also get the discount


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
        includes_upgrades=True,
    ),
)

# How much a running campaign lifts sales of its product (1.0 = no effect).
# Upgrade lifts are set with the planted events below.
CAMPAIGN_SALES_LIFT = {"CMP01": 1.10, "CMP02": 1.12, "CMP03": 1.08}

# ---------------------------------------------------------------------------
# Monthly simulation: demand and sales
# ---------------------------------------------------------------------------

# Market demand growth per year. Total sales grow faster (about 8% a year)
# because a growing customer base also brings more cross-sell.
YEARLY_GROWTH = 0.05
# Demand by calendar month: peaks in March (financial year end) and December,
# a dip in April (New Year holidays).
SEASONALITY = {
    1: 1.00, 2: 0.95, 3: 1.20, 4: 0.75, 5: 0.95, 6: 1.00,
    7: 1.00, 8: 1.00, 9: 1.00, 10: 1.05, 11: 1.05, 12: 1.15,
}

NEW_CUSTOMERS_PER_MONTH = 170  # in an average month of the first year

# Products a new customer signs up for on day one (same keys as OPENING_HOLDINGS).
NEW_CUSTOMER_HOLDINGS = {
    "Micro": {"broadband": 0.95, "fibre_share": 0.45, "BTV": 0.10, "CMOB": 0.15},
    "SME": {"broadband": 0.95, "fibre_share": 0.65, "BTV": 0.15, "CMOB": 0.30},
    "Corporate": {"broadband": 0.95, "fibre_share": 0.90, "BTV": 0.20, "CMOB": 0.60},
}

# Monthly chance that an existing customer adds a product they do not hold yet.
CROSS_SELL_RATE = {"broadband": 0.020, "BTV": 0.014, "CMOB": 0.016}
# Monthly chance that a wireless broadband line is upgraded to fibre.
UPGRADE_RATE = 0.004

# ---------------------------------------------------------------------------
# Monthly simulation: churn
# ---------------------------------------------------------------------------

# Monthly chance of disconnection before the multipliers below.
BASE_CHURN = {"BFIB": 0.005, "BWBB": 0.009, "BTV": 0.0075, "CMOB": 0.005}
CONTRACT_CHURN = {0: 1.6, 12: 0.8, 24: 0.5}
SEGMENT_CHURN = {"Micro": 1.4, "SME": 0.9, "Corporate": 0.5}

TICKET_MEMORY_MONTHS = 3  # tickets in this many past months raise churn
TICKET_CHURN_LIFT = 0.4  # +40% churn per recent ticket ...
TICKET_CHURN_CAP = 3.0  # ... up to 3x

# Base reason weights. "Business closed" stays modest because one closure also
# ends every other product the business holds.
CHURN_REASONS = {
    "Price": 0.20,
    "Competitor offer": 0.15,
    "Service quality": 0.15,
    "Business closed": 0.14,
    "Relocation": 0.14,
    "Other": 0.22,
}
SERVICE_REASON_LIFT = 4.0  # "Service quality" weight with 2+ recent tickets
PRICE_REASON_LIFT = 3.0  # "Price" weight soon after a price rise
MICRO_CLOSURE_LIFT = 1.5  # "Business closed" weight for micro businesses


@dataclass(frozen=True)
class PriceRevision:
    effective: date
    increases: dict[str, float]  # product code -> fractional rise


PRICE_REVISIONS: tuple[PriceRevision, ...] = (
    PriceRevision(date(2026, 1, 1), {"BWBB": 0.08, "BTV": 0.06}),
)
PRICE_RISE_CHURN_MONTHS = 3  # churn stays higher for this many months ...
PRICE_RISE_CHURN_LIFT = 1.6  # ... by this factor, for existing subscriptions

# ---------------------------------------------------------------------------
# Monthly simulation: support tickets
# ---------------------------------------------------------------------------

# Expected tickets per active subscription per month, before customer proneness.
TICKET_RATE = {"BFIB": 0.11, "BWBB": 0.19, "BTV": 0.095, "CMOB": 0.06}
# Some customers report far more faults than others (gamma shape; lower = more uneven).
FAULT_PRONENESS_SHAPE = 1.5

TICKET_CATEGORIES = {
    "Broadband": {"Fault": 0.40, "Slow speed": 0.25, "Billing query": 0.15,
                  "Service request": 0.12, "Complaint": 0.08},
    "TV": {"Fault": 0.45, "Slow speed": 0.00, "Billing query": 0.20,
           "Service request": 0.25, "Complaint": 0.10},
    "Mobile": {"Fault": 0.25, "Slow speed": 0.15, "Billing query": 0.30,
               "Service request": 0.22, "Complaint": 0.08},
}
TICKET_PRIORITY = {
    "Micro": {"Low": 0.45, "Medium": 0.45, "High": 0.10},
    "SME": {"Low": 0.35, "Medium": 0.50, "High": 0.15},
    "Corporate": {"Low": 0.25, "Medium": 0.50, "High": 0.25},
}
RESOLUTION_DAYS = {"High": (0, 2), "Medium": (1, 5), "Low": (2, 10)}  # (fastest, slowest)

# ---------------------------------------------------------------------------
# Billing and collections
# ---------------------------------------------------------------------------

PAYMENT_TERMS_DAYS = 30

# How customers pay: share of each payer type per segment ...
PAYER_MIX = {
    "Micro": {"prompt": 0.48, "normal": 0.33, "slow": 0.13, "defaulter": 0.06},
    "SME": {"prompt": 0.57, "normal": 0.31, "slow": 0.09, "defaulter": 0.03},
    "Corporate": {"prompt": 0.67, "normal": 0.27, "slow": 0.05, "defaulter": 0.01},
}


@dataclass(frozen=True)
class PayerBehaviour:
    fastest_days: int
    slowest_days: int
    never_pays: float  # chance that an invoice is never paid


# ... and how each payer type behaves.
PAYER_BEHAVIOUR = {
    "prompt": PayerBehaviour(2, 14, 0.0),
    "normal": PayerBehaviour(8, 27, 0.0),
    "slow": PayerBehaviour(20, 55, 0.0),
    "defaulter": PayerBehaviour(35, 90, 0.7),
}

PAYMENT_METHOD_MIX = {
    "Micro": {"Cash": 0.35, "Card": 0.25, "Bank transfer": 0.25, "Cheque": 0.15},
    "SME": {"Bank transfer": 0.45, "Cheque": 0.25, "Card": 0.20, "Cash": 0.10},
    "Corporate": {"Bank transfer": 0.70, "Cheque": 0.25, "Card": 0.05},
}
CHEQUE_EXTRA_DAYS = 3  # cheques take longer to clear

# ---------------------------------------------------------------------------
# Targets
# ---------------------------------------------------------------------------

TARGET_STRETCH = 1.05  # targets sit 5% above the planned run-rate

# ---------------------------------------------------------------------------
# Planted business events: the analysis in later phases must find these
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PartnerExit:
    district_code: str
    last_day: date  # last day of the partnership
    sales_factor: float  # sales capacity its account managers keep afterwards


# 1. The Kurunegala partner stops working with NexaTel Lanka after June 2026.
#    Its account managers stay on but sell directly, at a fraction of the volume.
PARTNER_EXIT = PartnerExit("KRN", date(2026, 6, 30), 0.2)


@dataclass(frozen=True)
class CompetitorLaunch:
    start: date
    district_codes: tuple[str, ...]
    product_code: str
    churn_lift: float  # churn multiplier on that product there
    reason_lift: float  # weight multiplier on the "Competitor offer" reason
    sales_factor: float  # appeal of new sales of that product there


# 2. A rival fibre offer launches in Galle and Matara in August 2026.
COMPETITOR_LAUNCH = CompetitorLaunch(date(2026, 8, 1), ("GLL", "MTR"), "BFIB", 7.0, 15.0, 0.4)


@dataclass(frozen=True)
class CollectionSlowdown:
    province_code: str
    first_invoice_month: date
    last_invoice_month: date
    slip_share: float  # share of invoices paid much later than the customer's habit
    extra_days: tuple[int, int]  # (fewest, most) extra days for those invoices


# 3. Eastern Province payments slow down for invoices from September to November 2026.
COLLECTION_SLOWDOWN = CollectionSlowdown("EP", date(2026, 9, 1), date(2026, 11, 1), 0.15, (25, 60))

# 4. The Fibre Upgrade campaign (CMP03) pulls many wireless customers onto fibre.
CAMPAIGN_UPGRADE_LIFT = {"CMP03": 2.3}

# ---------------------------------------------------------------------------
# Messy raw data: applied to the written files only, after validation
# ---------------------------------------------------------------------------

# Share of rows affected by each rule.
MESSY_RATES = {
    "duplicate_orders": 0.01,
    "duplicate_payments": 0.01,
    "district_variants": 0.02,
    "missing_account_manager": 0.01,
    "day_first_dates": 0.02,
    "text_amounts": 0.02,
    "bad_amounts": 0.001,
    "late_october_payments": 0.02,
    "orphan_tickets": 0.001,
}

# Common misspellings typed into the customer district field.
DISTRICT_TYPOS = {
    "Colombo": "Colmbo", "Gampaha": "Gampha", "Kalutara": "Kaluthara", "Kandy": "Kandi",
    "Nuwara Eliya": "Nuwaraeliya", "Galle": "Gale", "Matara": "Mathara",
    "Hambantota": "Hambanthota", "Jaffna": "Jafna", "Batticaloa": "Batticalo",
    "Trincomalee": "Trincomali", "Kurunegala": "Kurunagala", "Anuradhapura": "Anuradapura",
    "Polonnaruwa": "Polonaruwa", "Monaragala": "Moneragala", "Ratnapura": "Rathnapura",
}
