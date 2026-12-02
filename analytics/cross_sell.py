"""Cross-sell dataset: broadband accounts that could add TV or mobile, one row per offer per month.

A row is a customer billed for broadband (fibre or wireless) on the 1st of a
month who is not billed for the offered product, Business TV or Corporate
Mobile, that day. The label is whether the customer orders that product during
the month. As for churn, every feature is known on the 1st.

Account manager features are measured on the months before only: how often
their own eligible customers bought an add-on, and how close they came to
target. Who manages an account can matter as much as who the customer is.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from analytics.config import BROADBAND, RANDOM_SEED

OFFERS = ("BTV", "CMOB")

CATEGORICAL = ["offer", "segment", "industry", "province_name", "broadband"]
NUMERIC = ["customer_months", "log_bill", "products_held", "tickets_3m", "campaign_on",
           "am_take_up_6m", "am_achievement_3m"]
FEATURES = CATEGORICAL + NUMERIC
FEATURE_NAMES = {
    "offer": "Product offered", "segment": "Segment", "industry": "Industry", "province_name": "Province",
    "broadband": "Broadband type", "customer_months": "Months as a customer", "log_bill": "Monthly bill",
    "products_held": "Products held", "tickets_3m": "Tickets, last 3 months",
    "campaign_on": "Campaign running for the product", "am_take_up_6m": "Account manager's take-up, 6 months",
    "am_achievement_3m": "Account manager's achievement, 3 months",
}

# An account manager's recent take-up rate is pulled towards the national rate as if
# this many extra eligible accounts had been seen, so a few lucky months do not dominate.
AM_PRIOR_WEIGHT = 200


def build_rows(invoices: pd.DataFrame, orders: pd.DataFrame, customers: pd.DataFrame,
               tickets: pd.DataFrame, kpi_am: pd.DataFrame, campaigns: pd.DataFrame,
               first_month: str, last_month: str) -> pd.DataFrame:
    """Labelled rows for every month from first_month to last_month.

    Rows are also built for earlier months, because the account manager features
    need six months of history; those months are dropped at the end.
    """
    holdings = _holdings_from_invoices(invoices)
    rows = _eligible_rows(holdings)
    rows = _add_label(rows, orders)
    rows = add_features(rows, holdings, customers, tickets, kpi_am, campaigns, history=rows)
    return rows[rows["month"].between(first_month, last_month)].reset_index(drop=True)


def build_scoring_rows(invoices: pd.DataFrame, orders: pd.DataFrame, disconnections: pd.DataFrame,
                       customers: pd.DataFrame, tickets: pd.DataFrame, kpi_am: pd.DataFrame,
                       campaigns: pd.DataFrame) -> pd.DataFrame:
    """Rows for the month after the data ends, using what each customer will hold on its 1st."""
    last = invoices["invoice_date"].max()
    month = last + pd.DateOffset(months=1)
    gone = set(disconnections["subscription_id"]) | set(orders["replaces_subscription_id"].dropna())
    live = invoices[invoices["invoice_date"].eq(last) & ~invoices["subscription_id"].isin(gone)]
    new = orders[orders["order_date"].dt.to_period("M").dt.to_timestamp().eq(last)]
    held = pd.concat([live[["customer_id", "account_manager_id", "product_code", "amount"]],
                      new[["customer_id", "account_manager_id", "product_code", "mrr"]].rename(
                          columns={"mrr": "amount"})])
    holdings = _holdings_table(held.assign(month=month))
    history_holdings = _holdings_from_invoices(invoices)
    history = _add_label(_eligible_rows(history_holdings), orders)
    rows = _eligible_rows(holdings)
    return add_features(rows, pd.concat([history_holdings, holdings]), customers, tickets, kpi_am, campaigns,
                        history=history)


def add_features(rows: pd.DataFrame, holdings: pd.DataFrame, customers: pd.DataFrame, tickets: pd.DataFrame,
                 kpi_am: pd.DataFrame, campaigns: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    rows = rows.merge(customers[["customer_id", "segment", "industry", "province_name", "district_name",
                                 "customer_since"]], on="customer_id", how="left", validate="many_to_one")
    rows["customer_months"] = ((rows["month"].dt.year - rows["customer_since"].dt.year) * 12
                               + rows["month"].dt.month - rows["customer_since"].dt.month).clip(lower=0)
    rows["campaign_on"] = _campaign_on(rows, campaigns)
    rows["tickets_3m"] = _customer_tickets(rows, tickets)
    rows = rows.merge(_am_take_up(history), on=["account_manager_id", "month"], how="left")
    rows = rows.merge(_am_achievement(kpi_am), on=["account_manager_id", "month"], how="left")
    rows["am_achievement_3m"] = rows["am_achievement_3m"].fillna(rows["am_achievement_3m"].median())

    categories = {
        "offer": list(OFFERS), "segment": ["Micro", "SME", "Corporate"],
        "industry": sorted(customers["industry"].dropna().unique()),
        "province_name": sorted(customers["province_name"].dropna().unique()),
        "broadband": ["Fibre", "Wireless"],
    }
    for column, values in categories.items():
        rows[column] = pd.Categorical(rows[column], categories=values)
    return rows


# -- models -----------------------------------------------------------------

def model_matrix(rows: pd.DataFrame) -> pd.DataFrame:
    matrix = rows[FEATURES].copy()
    for column in CATEGORICAL:
        matrix[column] = matrix[column].cat.codes
    return matrix


def logistic_model() -> Pipeline:
    prepare = ColumnTransformer([
        ("categories", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
        ("numbers", StandardScaler(), NUMERIC),
    ])
    return make_pipeline(prepare, LogisticRegression(max_iter=2000))


def boosting_model() -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        categorical_features=[FEATURES.index(column) for column in CATEGORICAL],
        learning_rate=0.03, max_iter=300, max_depth=3, min_samples_leaf=500,
        early_stopping=False, random_state=RANDOM_SEED,
    )


def baseline_rates(train: pd.DataFrame) -> pd.Series:
    """Past take-up by segment and offer: the rule of thumb without a model."""
    return train.groupby(["segment", "offer"], observed=True)["bought"].mean().rename("baseline")


# -- building blocks -----------------------------------------------------------

def _holdings_table(held: pd.DataFrame) -> pd.DataFrame:
    """One row per customer and month: products held, total bill and account manager."""
    table = held.pivot_table(index=["customer_id", "month"], columns="product_code", values="amount",
                             aggfunc="size", fill_value=0).gt(0)
    table = table.reindex(columns=list(BROADBAND) + list(OFFERS), fill_value=False)
    totals = held.groupby(["customer_id", "month"]).agg(bill=("amount", "sum"),
                                                        account_manager_id=("account_manager_id", "first"))
    return table.join(totals).reset_index()


def _holdings_from_invoices(invoices: pd.DataFrame) -> pd.DataFrame:
    return _holdings_table(invoices.rename(columns={"invoice_date": "month"})[
        ["customer_id", "account_manager_id", "product_code", "amount", "month"]])


def _eligible_rows(holdings: pd.DataFrame) -> pd.DataFrame:
    """One row per broadband customer, month and product they do not hold yet."""
    broadband = holdings[holdings["BFIB"] | holdings["BWBB"]].copy()
    broadband["broadband"] = np.where(broadband["BFIB"], "Fibre", "Wireless")
    broadband["products_held"] = broadband[list(BROADBAND) + list(OFFERS)].sum(axis=1)
    broadband["log_bill"] = np.log1p(broadband["bill"])
    frames = [broadband.loc[~broadband[offer]].assign(offer=offer) for offer in OFFERS]
    columns = ["customer_id", "month", "account_manager_id", "offer", "broadband", "products_held", "log_bill"]
    return pd.concat(frames, ignore_index=True)[columns]


def _add_label(rows: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    bought = orders[orders["order_type"].eq("New") & orders["product_code"].isin(OFFERS)].assign(
        month=lambda frame: frame["order_date"].dt.to_period("M").dt.to_timestamp())
    bought = bought[["customer_id", "month", "product_code"]].drop_duplicates().rename(
        columns={"product_code": "offer"}).assign(bought=1)
    rows = rows.merge(bought, on=["customer_id", "month", "offer"], how="left")
    rows["bought"] = rows["bought"].fillna(0).astype(int)
    return rows


def _campaign_on(rows: pd.DataFrame, campaigns: pd.DataFrame) -> np.ndarray:
    running = np.zeros(len(rows), dtype=int)
    for campaign in campaigns.dropna(subset=["product_code"]).itertuples():
        start = pd.Timestamp(campaign.start_date).to_period("M").to_timestamp()
        in_window = rows["month"].between(start, pd.Timestamp(campaign.end_date))
        running |= (in_window & rows["offer"].eq(campaign.product_code)).to_numpy()
    return running


def _customer_tickets(rows: pd.DataFrame, tickets: pd.DataFrame) -> np.ndarray:
    monthly = tickets.assign(month=tickets["opened_date"].dt.to_period("M").dt.to_timestamp()).groupby(
        ["customer_id", "month"]).size().rename("n").reset_index()
    total = np.zeros(len(rows))
    for back in (1, 2, 3):
        lagged = monthly.assign(month=monthly["month"] + pd.DateOffset(months=back))
        total += rows[["customer_id", "month"]].merge(lagged, on=["customer_id", "month"], how="left")[
            "n"].fillna(0).to_numpy()
    return total


def _am_take_up(history: pd.DataFrame) -> pd.DataFrame:
    """Each account manager's take-up over the six months before, smoothed towards the national rate."""
    monthly = history.groupby(["account_manager_id", "month"]).agg(eligible=("bought", "size"),
                                                                  bought=("bought", "sum")).reset_index()
    keys = monthly[["account_manager_id", "month"]].copy()
    extra = keys.assign(month=keys["month"] + pd.DateOffset(months=1))  # the month after the data ends
    keys = pd.concat([keys, extra]).drop_duplicates()
    totals = keys.assign(eligible=0.0, bought=0.0)
    for back in range(1, 7):
        lagged = monthly.assign(month=monthly["month"] + pd.DateOffset(months=back))
        joined = keys.merge(lagged, on=["account_manager_id", "month"], how="left")
        totals["eligible"] += joined["eligible"].fillna(0).to_numpy()
        totals["bought"] += joined["bought"].fillna(0).to_numpy()
    national = totals.groupby("month")[["bought", "eligible"]].transform("sum")
    prior = (national["bought"] / national["eligible"]).fillna(0)
    totals["am_take_up_6m"] = (totals["bought"] + AM_PRIOR_WEIGHT * prior) / (
        totals["eligible"] + AM_PRIOR_WEIGHT) * 100
    return totals[["account_manager_id", "month", "am_take_up_6m"]]


def _am_achievement(kpi_am: pd.DataFrame) -> pd.DataFrame:
    """Orders against target over the three months before, all products."""
    monthly = kpi_am.groupby(["account_manager_id", "month_start"])[["sales_units", "target_units"]].sum()
    monthly = monthly.reset_index().rename(columns={"month_start": "month"})
    months = sorted(monthly["month"].unique())
    keys = pd.MultiIndex.from_product([monthly["account_manager_id"].unique(),
                                       months + [months[-1] + pd.DateOffset(months=1)]],
                                      names=["account_manager_id", "month"]).to_frame(index=False)
    totals = keys.assign(sales=0.0, target=0.0)
    for back in (1, 2, 3):
        lagged = monthly.assign(month=monthly["month"] + pd.DateOffset(months=back))
        joined = keys.merge(lagged, on=["account_manager_id", "month"], how="left")
        totals["sales"] += joined["sales_units"].fillna(0).to_numpy()
        totals["target"] += joined["target_units"].fillna(0).to_numpy()
    totals["am_achievement_3m"] = (totals["sales"] / totals["target"] * 100).where(totals["target"] > 0)
    return totals[["account_manager_id", "month", "am_achievement_3m"]]
