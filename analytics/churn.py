"""Churn dataset: one row per subscription per month, with features known on the 1st.

Each month's base is every subscription billed on the 1st. Bills go out in
advance, so this is exactly the live base, the same base the churn KPI uses.
The label is whether the subscription is disconnected during that month.

Features use only what is known on the 1st of the month: the subscription and
its customer, that day's bill, and history before that day (support tickets,
payment behaviour, recent churn in the same district). Nothing from the month
being predicted is used, so a model trained on these rows can be used the same
way on the 1st of next month.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from analytics.config import PRODUCT_NAMES, RANDOM_SEED

CONTRACT_NAMES = {0: "Month-to-month", 12: "12 months", 24: "24 months"}

CATEGORICAL = ["product_code", "contract", "segment", "industry", "province_name"]
NUMERIC = [
    "tenure_months", "log_bill", "log_quantity", "bill_change_3m", "other_products",
    "tickets_1m", "tickets_3m", "high_priority_3m", "share_paid_late", "area_churn_3m",
]
FEATURES = CATEGORICAL + NUMERIC
FEATURE_NAMES = {
    "product_code": "Product", "contract": "Contract", "segment": "Segment", "industry": "Industry",
    "province_name": "Province", "tenure_months": "Months since start", "log_bill": "Monthly bill",
    "log_quantity": "Connections", "bill_change_3m": "Bill change, 3 months",
    "other_products": "Other products held", "tickets_1m": "Tickets, last month",
    "tickets_3m": "Tickets, last 3 months", "high_priority_3m": "High-priority tickets, 3 months",
    "share_paid_late": "Share of bills paid late", "area_churn_3m": "Recent churn in district",
}

# Recent churn in a district is noisy where the base is small, so each rate is pulled
# towards the product's national rate as if this many extra subscriptions had been seen.
AREA_PRIOR_WEIGHT = 300


def build_snapshots(
    invoices: pd.DataFrame,
    subscriptions: pd.DataFrame,
    customers: pd.DataFrame,
    tickets: pd.DataFrame,
    payments: pd.DataFrame,
    disconnections: pd.DataFrame,
    first_month: str,
    last_month: str,
) -> pd.DataFrame:
    """Labelled rows for every month from first_month to last_month (month starts)."""
    months = pd.date_range(first_month, last_month, freq="MS")
    base = invoices[invoices["invoice_date"].isin(months)].rename(columns={"invoice_date": "month"})
    base = base[["month", "subscription_id", "customer_id", "account_manager_id", "product_code",
                 "contract_months", "quantity", "amount"]]
    ended = disconnections.assign(month=disconnections["disconnection_date"].dt.to_period("M").dt.to_timestamp())
    base = base.merge(ended[["subscription_id", "month"]].assign(churned=1), on=["subscription_id", "month"],
                      how="left")
    base["churned"] = base["churned"].fillna(0).astype(int)
    return add_features(base, invoices, subscriptions, customers, tickets, payments, disconnections)


def build_scoring_base(invoices: pd.DataFrame, disconnections: pd.DataFrame,
                       orders: pd.DataFrame) -> pd.DataFrame:
    """Subscriptions still live after the last month of data, dated the 1st of the next month.

    Their bill for the new month is not issued yet, so the last bill stands in for it.
    """
    last = invoices["invoice_date"].max()
    live = invoices[invoices["invoice_date"].eq(last)]
    gone = set(disconnections["subscription_id"]) | set(orders["replaces_subscription_id"].dropna())
    live = live[~live["subscription_id"].isin(gone)]
    return live.assign(month=last + pd.DateOffset(months=1))[
        ["month", "subscription_id", "customer_id", "account_manager_id", "product_code",
         "contract_months", "quantity", "amount"]]


def add_features(base: pd.DataFrame, invoices: pd.DataFrame, subscriptions: pd.DataFrame,
                 customers: pd.DataFrame, tickets: pd.DataFrame, payments: pd.DataFrame,
                 disconnections: pd.DataFrame) -> pd.DataFrame:
    rows = base.copy()
    rows["contract"] = rows["contract_months"].map(CONTRACT_NAMES)
    rows = rows.merge(customers[["customer_id", "segment", "industry", "district_code", "district_name",
                                 "province_name"]],
                      on="customer_id", how="left", validate="many_to_one")

    start = subscriptions.set_index("subscription_id")["start_date"]
    rows["tenure_months"] = _months_between(rows["subscription_id"].map(start), rows["month"]).clip(lower=0)
    rows["log_bill"] = np.log1p(rows["amount"])
    rows["log_quantity"] = np.log1p(rows["quantity"])
    rows["bill_change_3m"] = _bill_change(rows, invoices, months_back=3)
    rows["other_products"] = rows.groupby(["customer_id", "month"])["product_code"].transform("nunique") - 1

    rows = _add_ticket_counts(rows, tickets)
    rows["share_paid_late"] = _share_paid_late(rows, invoices, payments)
    rows["area_churn_3m"] = _area_churn(rows, invoices, disconnections, customers)

    # Fixed category lists, so a value gets the same code in training and in scoring.
    categories = {
        "product_code": list(PRODUCT_NAMES), "contract": list(CONTRACT_NAMES.values()),
        "segment": ["Micro", "SME", "Corporate"],
        "industry": sorted(customers["industry"].dropna().unique()),
        "province_name": sorted(customers["province_name"].dropna().unique()),
    }
    for column, values in categories.items():
        rows[column] = pd.Categorical(rows[column], categories=values)
    return rows


# -- models -----------------------------------------------------------------

def model_matrix(rows: pd.DataFrame) -> pd.DataFrame:
    """Features with categories as integer codes, the form the boosting model and SHAP need."""
    matrix = rows[FEATURES].copy()
    for column in CATEGORICAL:
        matrix[column] = matrix[column].cat.codes
    return matrix


def logistic_model() -> Pipeline:
    """Logistic regression on one-hot categories and standardised numbers."""
    prepare = ColumnTransformer([
        ("categories", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
        ("numbers", StandardScaler(), NUMERIC),
    ])
    return make_pipeline(prepare, LogisticRegression(max_iter=2000))


def boosting_model() -> HistGradientBoostingClassifier:
    """Shallow trees, a slow learning rate and large leaves: churn is rare and noisy."""
    return HistGradientBoostingClassifier(
        categorical_features=[FEATURES.index(column) for column in CATEGORICAL],
        learning_rate=0.03, max_iter=400, max_depth=3, min_samples_leaf=1000,
        early_stopping=False, random_state=RANDOM_SEED,
    )


def baseline_rates(train: pd.DataFrame) -> pd.Series:
    """Churn rate by product and contract: the rule of thumb without a model."""
    return train.groupby(["product_code", "contract"], observed=True)["churned"].mean().rename("baseline")


# Features an account manager can act on or talk about, in the order they are checked.
REASON_FEATURES = ["contract", "tickets_3m", "tickets_1m", "high_priority_3m", "area_churn_3m",
                   "bill_change_3m", "segment", "share_paid_late", "tenure_months", "product_code"]
# Recent churn in a district counts as a reason only this far above the product's national level.
HOT_AREA_RATIO = 1.5


def main_reasons(contributions: pd.DataFrame, rows: pd.DataFrame) -> list[str]:
    """For each row, the actionable feature that adds most to its risk, as a short sentence.

    contributions holds one SHAP value per feature and row. Features that lower
    the risk are never given as reasons, and recent district churn only counts
    where it is clearly above the national level for the product.
    """
    national = rows.groupby("product_code", observed=True)["area_churn_3m"].transform("median")
    hot_area = (rows["area_churn_3m"] >= HOT_AREA_RATIO * national).to_numpy()
    values = contributions[REASON_FEATURES].to_numpy()
    reasons = []
    for i, (_, row) in enumerate(rows.iterrows()):
        order = np.argsort(-values[i])
        text = "Several small factors"
        for j in order:
            feature = REASON_FEATURES[j]
            if values[i, j] <= 0:
                break
            if feature == "area_churn_3m" and not hot_area[i]:
                continue
            text = reason_text(feature, row)
            break
        reasons.append(text)
    return reasons


def reason_text(feature: str, row: pd.Series) -> str:
    """A short reason an account manager can act on."""
    value = row[feature]
    if feature == "contract":
        return f"{value} contract"
    if feature == "segment":
        return f"{value} business"
    if feature == "product_code":
        return f"{PRODUCT_NAMES[value]} line"
    if feature in ("tickets_1m", "tickets_3m", "high_priority_3m"):
        return f"{int(row['tickets_3m'])} support tickets in 3 months"
    if feature == "area_churn_3m":
        return f"High recent churn in {row['district_name']}"
    if feature == "bill_change_3m":
        return "Recent price rise"
    if feature == "share_paid_late":
        return "Pays late"
    if feature == "tenure_months":
        return "New line" if value < 6 else "Long-standing line"
    return FEATURE_NAMES[feature]


# -- feature helpers ---------------------------------------------------------

def _months_between(start: pd.Series, end: pd.Series) -> pd.Series:
    return (end.dt.year - start.dt.year) * 12 + (end.dt.month - start.dt.month)


def _shift(months: pd.Series, by: int) -> pd.Series:
    return months + pd.DateOffset(months=by)


def _bill_change(rows: pd.DataFrame, invoices: pd.DataFrame, months_back: int) -> pd.Series:
    """Relative change from the bill a few months earlier: shows price rises; 0 for newer lines."""
    earlier = invoices[["subscription_id", "invoice_date", "amount"]].rename(
        columns={"invoice_date": "month", "amount": "earlier_amount"})
    earlier["month"] = _shift(earlier["month"], months_back)
    joined = rows[["subscription_id", "month", "amount"]].merge(earlier, on=["subscription_id", "month"],
                                                                 how="left")
    return (joined["amount"] / joined["earlier_amount"] - 1).fillna(0).to_numpy()


def _add_ticket_counts(rows: pd.DataFrame, tickets: pd.DataFrame) -> pd.DataFrame:
    """Tickets on the subscription opened in the month before, and in the three months before."""
    opened = tickets.dropna(subset=["subscription_id"]).assign(
        month=tickets["opened_date"].dt.to_period("M").dt.to_timestamp(),
        high=tickets["priority"].eq("High").astype(int),
    )
    monthly = opened.groupby(["subscription_id", "month"]).agg(n=("ticket_id", "size"), high=("high", "sum"))
    monthly = monthly.reset_index()
    rows = rows.assign(tickets_1m=0, tickets_3m=0, high_priority_3m=0)
    for back in (1, 2, 3):
        lagged = monthly.assign(month=_shift(monthly["month"], back))
        joined = rows[["subscription_id", "month"]].merge(lagged, on=["subscription_id", "month"], how="left")
        n, high = joined["n"].fillna(0).to_numpy(), joined["high"].fillna(0).to_numpy()
        if back == 1:
            rows["tickets_1m"] = n
        rows["tickets_3m"] += n
        rows["high_priority_3m"] += high
    return rows


def _share_paid_late(rows: pd.DataFrame, invoices: pd.DataFrame, payments: pd.DataFrame) -> np.ndarray:
    """Share of the customer's bills from two to six months back not paid in full by the due date.

    The month just before is left out: its bills fall due around the 1st, so
    whether they were paid on time is not settled yet.
    """
    on_time = payments[payments["is_on_time"] & ~payments["is_bad_amount"]].groupby("invoice_id")[
        "collected_amount"].sum()
    bills = invoices[["invoice_id", "customer_id", "invoice_date", "amount"]].assign(
        late=lambda frame: (frame["invoice_id"].map(on_time).fillna(0) < frame["amount"] - 0.005).astype(int))
    monthly = bills.groupby(["customer_id", "invoice_date"]).agg(bills=("late", "size"), late=("late", "sum"))
    monthly = monthly.reset_index()

    keys = rows[["customer_id", "month"]].drop_duplicates()
    totals = keys.assign(bills=0.0, late=0.0)
    for back in range(2, 7):
        lagged = monthly.assign(month=_shift(monthly["invoice_date"], back)).drop(columns="invoice_date")
        joined = keys.merge(lagged, on=["customer_id", "month"], how="left")
        totals["bills"] += joined["bills"].fillna(0).to_numpy()
        totals["late"] += joined["late"].fillna(0).to_numpy()
    totals["share_paid_late"] = (totals["late"] / totals["bills"]).where(totals["bills"] > 0, 0.0)
    return rows[["customer_id", "month"]].merge(totals, on=["customer_id", "month"], how="left")[
        "share_paid_late"].to_numpy()


def _area_churn(rows: pd.DataFrame, invoices: pd.DataFrame, disconnections: pd.DataFrame,
                customers: pd.DataFrame) -> np.ndarray:
    """Churn rate for the same district and product over the three months before, smoothed."""
    district = customers.set_index("customer_id")["district_name"]
    billed = invoices.assign(district_name=invoices["customer_id"].map(district)).groupby(
        ["district_name", "product_code", "invoice_date"]).size().rename("billed")
    lost = disconnections.assign(
        district_name=disconnections["customer_id"].map(district),
        invoice_date=disconnections["disconnection_date"].dt.to_period("M").dt.to_timestamp(),
    ).groupby(["district_name", "product_code", "invoice_date"]).size().rename("lost")
    cells = pd.concat([billed, lost], axis=1).fillna(0).reset_index()

    keys = rows[["district_name", "product_code", "month"]].drop_duplicates()
    totals = keys.assign(billed=0.0, lost=0.0)
    for back in (1, 2, 3):
        lagged = cells.assign(month=_shift(cells["invoice_date"], back)).drop(columns="invoice_date")
        joined = keys.merge(lagged, on=["district_name", "product_code", "month"], how="left")
        totals["billed"] += joined["billed"].fillna(0).to_numpy()
        totals["lost"] += joined["lost"].fillna(0).to_numpy()

    national = totals.groupby(["product_code", "month"])[["lost", "billed"]].transform("sum")
    prior = (national["lost"] / national["billed"]).fillna(0)
    totals["area_churn_3m"] = (totals["lost"] + AREA_PRIOR_WEIGHT * prior) / (totals["billed"] + AREA_PRIOR_WEIGHT) * 100
    return rows[["district_name", "product_code", "month"]].merge(
        totals, on=["district_name", "product_code", "month"], how="left")["area_churn_3m"].to_numpy()
