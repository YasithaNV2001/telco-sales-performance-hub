"""Build the business reports in reports/ from the marts and the model results.

Usage, from the project root:
    python -m scripts.build_reports                  # weekly review and monthly pack
    python -m scripts.build_reports --only weekly    # reports/weekly_review_<week end>.md
    python -m scripts.build_reports --only monthly   # reports/monthly_review_<month>.pptx

Tables are read through analytics.data (the local cache, Snowflake, or the
newest backup), so every figure in the reports is computed, never typed. The
commentary (headlines and actions) is written for the period each report
covers; the figures inside it are filled in from the data.

Monthly targets are spread evenly over the days of the month, so a week's
target is 7/30 of November's and the month-to-date target to the 29th is 29/30.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # files only, no window

import matplotlib.pyplot as plt
import pandas as pd

from analytics import charts
from analytics.config import PROJECT_ROOT
from analytics.data import load_all

REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

WEEK_START, WEEK_END = pd.Timestamp("2026-11-23"), pd.Timestamp("2026-11-29")   # Monday to Sunday
REVIEW_MONTH = pd.Timestamp("2026-11-01")


# -- weekly review --------------------------------------------------------------

@dataclass
class WeeklyFigures:
    managers: pd.DataFrame      # one row per account manager
    provinces: pd.DataFrame     # one row per province
    previous_week_orders: int
    month_target: float
    days_in_month: int
    days_to_date: int


def weekly_figures(orders: pd.DataFrame, targets: pd.DataFrame, managers: pd.DataFrame) -> WeeklyFigures:
    month_start = WEEK_END.to_period("M").to_timestamp()
    days_in_month = month_start.days_in_month
    days_to_date = WEEK_END.day
    # Targets are stored as small integers: convert before scaling, or the products overflow.
    target = (targets[targets["target_month"].eq(month_start)]
              .groupby("account_manager_id")["target_units"].sum().astype(float))

    def count(start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
        return orders[orders["order_date"].between(start, end)].groupby("account_manager_id").size()

    frame = pd.DataFrame({
        "month_target": target,
        "week": count(WEEK_START, WEEK_END),
        "month_to_date": count(month_start, WEEK_END),
    }).fillna(0)
    frame["week_target"] = frame["month_target"] * 7 / days_in_month
    frame["mtd_target"] = frame["month_target"] * days_to_date / days_in_month
    frame["mtd_pct"] = frame["month_to_date"] / frame["mtd_target"] * 100
    frame["gap"] = frame["month_to_date"] - frame["mtd_target"]
    frame = frame.join(managers.set_index("account_manager_id")[
        ["account_manager_name", "district_name", "province_name"]])

    provinces = frame.groupby("province_name")[["week", "week_target", "month_to_date", "mtd_target"]].sum()
    provinces["week_pct"] = provinces["week"] / provinces["week_target"] * 100
    provinces["mtd_pct"] = provinces["month_to_date"] / provinces["mtd_target"] * 100

    previous = int(count(WEEK_START - pd.Timedelta(days=7), WEEK_START - pd.Timedelta(days=1)).sum())
    return WeeklyFigures(frame, provinces.sort_values("mtd_pct", ascending=False), previous,
                         float(target.sum()), days_in_month, days_to_date)


def province_chart(provinces: pd.DataFrame, path: Path) -> None:
    charts.use_style()
    data = provinces.sort_values("mtd_pct")
    colours = [charts.BLUE if value >= 100 else charts.ORANGE for value in data["mtd_pct"]]
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    bars = ax.barh(data.index, data["mtd_pct"], color=colours, height=0.65)
    # One decimal, so 99.8% does not read as 100% on a bar coloured "below target".
    labels = ax.bar_label(bars, labels=[f"{value:.1f}%" for value in data["mtd_pct"]], padding=3,
                          color=charts.INK_2, fontsize=9)
    for label in labels:  # the target line passes behind the labels, not through them
        label.set_bbox({"facecolor": "white", "edgecolor": "none", "pad": 1})
    ax.axvline(100, color=charts.INK_2, linestyle="--", linewidth=1, zorder=0)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=charts.GRID)
    ax.set_xlim(0, data["mtd_pct"].max() * 1.15)
    charts.percent(ax, axis="x")
    ax.set_title("Orders against target by province, 1–29 November")
    charts.legend_patches(ax, {"At or above target": charts.BLUE, "Below target": charts.ORANGE},
                          loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _manager_table(rows: pd.DataFrame) -> list[str]:
    lines = ["| Account manager | District | This week | Month to date | Target to date | Achievement |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for row in rows.itertuples():
        lines.append(f"| {row.account_manager_name} | {row.district_name} | {row.week:.0f} | "
                     f"{row.month_to_date:.0f} | {row.mtd_target:.1f} | {row.mtd_pct:.0f}% |")
    return lines


def write_weekly_review(figures: WeeklyFigures) -> Path:
    managers, provinces = figures.managers, figures.provinces
    week, week_target = managers["week"].sum(), managers["week_target"].sum()
    mtd, mtd_target = managers["month_to_date"].sum(), managers["mtd_target"].sum()
    still_needed = figures.month_target - mtd
    ranked = managers.sort_values(["mtd_pct", "month_to_date"], ascending=False)
    top, bottom = ranked.head(5), ranked.tail(5).iloc[::-1]

    kurunegala = managers[managers["district_name"].eq("Kurunegala")]
    colombo = managers[managers["district_name"].eq("Colombo")]
    behind_colombo = colombo.sort_values("gap").head(3)
    western = provinces.loc["Western"]
    southern = provinces.loc["Southern"]
    north_central = provinces.loc["North Central"]

    stem = f"weekly_review_{WEEK_END:%Y-%m-%d}"
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    province_chart(provinces, FIGURES_DIR / f"{stem}.png")

    lines = [
        f"# Weekly sales review: {WEEK_START:%d} to {WEEK_END:%d %B %Y}",
        "",
        f"Enterprise sales, all regions · week {WEEK_END.isocalendar().week} · prepared Monday "
        f"{WEEK_END + pd.Timedelta(days=1):%d %B %Y} · all data is simulated",
        "",
        f"**This week: {week:.0f} orders against a target of {week_target:.0f} ({week / week_target:.0%}).** "
        f"Up from {figures.previous_week_orders} the week before. November so far: {mtd:.0f} orders against "
        f"{mtd_target:.0f} ({mtd / mtd_target:.0%}). **{still_needed:.0f} more orders today** reach the "
        f"monthly target of {figures.month_target:.0f}.",
        "",
        "| | This week | November to date |",
        "| --- | ---: | ---: |",
        f"| Orders | {week:.0f} | {mtd:.0f} |",
        f"| Target | {week_target:.0f} | {mtd_target:.0f} |",
        f"| Achievement | {week / week_target:.0%} | {mtd / mtd_target:.0%} |",
        "",
        "## By province",
        "",
        f"![Orders against target by province](figures/{stem}.png)",
        "",
        "| Province | This week | Target | Achievement | November to date |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for name, row in provinces.iterrows():
        lines.append(f"| {name} | {row['week']:.0f} | {row['week_target']:.1f} | {row['week_pct']:.0f}% | "
                     f"{row['mtd_pct']:.1f}% |")
    lines += ["", "## Account managers, November to date", "", "**Top 5**", ""]
    lines += _manager_table(top)
    lines += ["", "**Bottom 5**", ""]
    lines += _manager_table(bottom)
    lines += [
        "",
        "## Three actions this week",
        "",
        f"1. **Kurunegala: decide on a new partner.** Its three account managers have "
        f"{kurunegala['month_to_date'].sum():.0f} orders between them this month, against "
        f"{kurunegala['mtd_target'].sum():.0f} expected. The partner left in June, and this will not recover "
        "on its own.",
        f"2. **Colombo: pipeline review with the team leader.** Western Province is "
        f"{western['mtd_target'] - western['month_to_date']:.0f} orders behind for the month, "
        f"{-colombo['gap'].sum():.0f} of them in Colombo, where {int((colombo['gap'] < 0).sum())} of "
        f"{len(colombo)} account managers are behind. Start with "
        + ", ".join(f"{r.account_manager_name} ({r.month_to_date:.0f} of {r.mtd_target:.0f})"
                    for r in behind_colombo.itertuples()) + ".",
        f"3. **Galle and Matara: sell and protect.** Southern Province is at {southern['mtd_pct']:.0f}% of "
        "target, but fibre customers there are leaving for a rival offer. Ask its strongest account managers to "
        "call the high-risk fibre lines on December's retention watchlist (Power BI, Predictions page). "
        f"North Central, with {north_central['week']:.0f} order this week, needs a check-in too.",
        "",
        "---",
        "",
        f"Targets: each account manager's November target spread evenly over {figures.days_in_month} days, so "
        f"a week's target is 7/{figures.days_in_month} of the month. Achievement percentages for a single "
        "account manager move a lot on small numbers; the month-to-date view is the fairer one.",
    ]
    path = REPORTS_DIR / f"{stem}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# -- entry point ----------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the business reports.")
    parser.add_argument("--only", choices=["weekly", "monthly"], help="build one report only")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    tables = load_all(["fact_sales_orders", "fact_targets", "dim_account_manager"])
    if args.only in (None, "weekly"):
        figures = weekly_figures(tables["fact_sales_orders"], tables["fact_targets"],
                                 tables["dim_account_manager"])
        path = write_weekly_review(figures)
        print(f"Weekly review: {path.relative_to(PROJECT_ROOT).as_posix()}")
    if args.only in (None, "monthly"):
        from scripts.monthly_pack import build_monthly_pack   # needs python-pptx
        path = build_monthly_pack(REVIEW_MONTH)
        print(f"Monthly pack: {path.relative_to(PROJECT_ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
