"""Settings shared by the analysis notebooks and models."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Local copies of Snowflake tables, so notebooks re-run without querying Snowflake.
CACHE_DIR = PROJECT_ROOT / "data" / "cache"
# Phase 6 backups (data/backup/YYYY-MM-DD/), used when Snowflake is not reachable.
BACKUP_ROOT = PROJECT_ROOT / "data" / "backup"
# Public datasets downloaded for validation; not kept in Git.
EXTERNAL_DIR = PROJECT_ROOT / "data" / "external"
# Model outputs (scores, lists, forecasts) waiting to be written to Snowflake's ML schema.
PREDICTIONS_DIR = PROJECT_ROOT / "data" / "predictions"

# The data covers December 2024 to November 2026, one row per month where monthly.
FIRST_MONTH = pd.Timestamp("2024-12-01")
LAST_MONTH = pd.Timestamp("2026-11-01")

RANDOM_SEED = 42

PRODUCT_NAMES = {
    "BFIB": "Business Fibre",
    "BWBB": "Business Wireless Broadband",
    "BTV": "Business TV",
    "CMOB": "Corporate Mobile",
}
BROADBAND = ("BFIB", "BWBB")
