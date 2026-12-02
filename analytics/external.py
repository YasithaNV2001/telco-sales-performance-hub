"""Public data used to test the project's methods on real customers.

IBM's Telco Customer Churn sample (7,043 customers of a telecom company, one
snapshot; Churn = left within the last month) is published in IBM's
telco-customer-churn-on-icp4d repository on GitHub. It is downloaded on first
use into data/external/, which Git ignores, and checked against a fixed SHA-256
fingerprint so every run uses exactly the same file.
"""

from __future__ import annotations

import hashlib
import urllib.request

import pandas as pd

from analytics.config import EXTERNAL_DIR

IBM_TELCO_URL = ("https://raw.githubusercontent.com/IBM/telco-customer-churn-on-icp4d/"
                 "master/data/Telco-Customer-Churn.csv")
IBM_TELCO_SHA256 = "16320c9c1ec72448db59aa0a26a0b95401046bef5d02fd3aeb906448e3055e91"
IBM_TELCO_FILE = EXTERNAL_DIR / "ibm_telco_customer_churn.csv"

IBM_CATEGORICAL = [
    "gender", "SeniorCitizen", "Partner", "Dependents", "PhoneService", "MultipleLines", "InternetService",
    "OnlineSecurity", "OnlineBackup", "DeviceProtection", "TechSupport", "StreamingTV", "StreamingMovies",
    "Contract", "PaperlessBilling", "PaymentMethod",
]
IBM_NUMERIC = ["tenure", "MonthlyCharges", "TotalCharges"]


class ChecksumMismatch(RuntimeError):
    """The downloaded file is not the one this analysis was built on."""


def load_ibm_telco() -> pd.DataFrame:
    """The IBM churn sample with numeric charges and a 0/1 churn label."""
    if not IBM_TELCO_FILE.is_file():
        _download()
    _verify(IBM_TELCO_FILE.read_bytes())
    frame = pd.read_csv(IBM_TELCO_FILE)
    # New customers (tenure 0) have a blank total; they have not been charged yet.
    frame["TotalCharges"] = pd.to_numeric(frame["TotalCharges"], errors="coerce").fillna(0.0)
    frame["SeniorCitizen"] = frame["SeniorCitizen"].map({0: "No", 1: "Yes"})
    frame["churned"] = frame["Churn"].eq("Yes").astype(int)
    for column in IBM_CATEGORICAL:
        frame[column] = frame[column].astype("category")
    return frame


def _download() -> None:
    request = urllib.request.Request(IBM_TELCO_URL, headers={"User-Agent": "python-urllib"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read()
    _verify(data)
    IBM_TELCO_FILE.parent.mkdir(parents=True, exist_ok=True)
    IBM_TELCO_FILE.write_bytes(data)


def _verify(data: bytes) -> None:
    digest = hashlib.sha256(data).hexdigest()
    if digest != IBM_TELCO_SHA256:
        raise ChecksumMismatch(f"IBM Telco file has SHA-256 {digest}, expected {IBM_TELCO_SHA256}")
