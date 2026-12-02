"""How well a score ranks the cases that matter: churners, or customers about to buy.

The sales team can only call so many customers, so the key question is how many
of the real cases sit in the top of the list. Recall in the top 10% answers
that directly; ROC-AUC and average precision summarise the whole ranking.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score


def top_share_recall(y_true: np.ndarray, score: np.ndarray, share: float = 0.10) -> float:
    """Share of all positive cases found in the top `share` of rows by score."""
    y_true, score = np.asarray(y_true), np.asarray(score)
    top = max(1, int(round(len(score) * share)))
    order = np.argsort(-score, kind="stable")[:top]
    return y_true[order].sum() / max(y_true.sum(), 1)


def ranking_metrics(y_true: np.ndarray, score: np.ndarray) -> dict[str, float]:
    base_rate = float(np.mean(y_true))
    recall = top_share_recall(y_true, score, 0.10)
    return {
        "roc_auc": roc_auc_score(y_true, score),
        "average_precision": average_precision_score(y_true, score),
        "recall_top_10pct": recall,
        "lift_top_10pct": recall / 0.10,
        "base_rate": base_rate,
    }


def compare(y_true: np.ndarray, scores: dict[str, np.ndarray]) -> pd.DataFrame:
    """One row of ranking metrics per model."""
    return pd.DataFrame({name: ranking_metrics(y_true, score) for name, score in scores.items()}).T


def decile_table(y_true: np.ndarray, score: np.ndarray) -> pd.DataFrame:
    """Rows split into ten equal groups by score, riskiest first."""
    frame = pd.DataFrame({"y": np.asarray(y_true), "score": np.asarray(score)})
    frame["decile"] = pd.qcut(frame["score"].rank(method="first", ascending=False), 10, labels=range(1, 11))
    table = frame.groupby("decile", observed=True).agg(rows=("y", "size"), cases=("y", "sum"),
                                                       mean_score=("score", "mean"))
    table["rate"] = table["cases"] / table["rows"]
    table["share_of_cases"] = table["cases"] / table["cases"].sum()
    table["cumulative_share"] = table["share_of_cases"].cumsum()
    return table


ScoreFunction = Callable[[pd.DataFrame, pd.DataFrame], np.ndarray]


def walk_forward(rows: pd.DataFrame, test_months: list[str], label: str,
                 models: dict[str, ScoreFunction], keep: list[str] | None = None) -> pd.DataFrame:
    """Retrain every month, as the business would: train on all earlier months, score the next.

    Each model is a function (train rows, test rows) -> scores. Returns the test
    rows with the label, any columns in `keep`, and one score column per model.
    """
    results = []
    for month in pd.to_datetime(test_months):
        train, test = rows[rows["month"] < month], rows[rows["month"] == month]
        scored = test[["month", label] + (keep or [])].copy()
        for name, score in models.items():
            scored[name] = score(train, test)
        results.append(scored)
    return pd.concat(results)
