"""Draw the project's architecture diagram: docs/architecture.png and docs/architecture.svg.

Usage, from the project root:
    python -m scripts.draw_architecture

Data moves left to right: simulated files, the Snowflake layers, then the
tools that read them. Python writes model results back into Snowflake's ML
schema, which the Power BI report reads.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from analytics.config import PROJECT_ROOT

INK, MUTED, LINE = "#191919", "#595959", "#c2c7ce"
PANEL, SNOW, WHITE = "#f3f4f6", "#e9f2fc", "#ffffff"
BLUE, ORANGE = "#257de0", "#f47230"
FONT = ["Segoe UI", "DejaVu Sans"]


def box(ax, x, y, w, h, title, lines, fill=WHITE, edge=LINE, title_colour=INK):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.2",
                                facecolor=fill, edgecolor=edge, linewidth=1.2))
    ax.text(x + 2, y + h - 2.2, title, fontsize=12.5, fontweight="bold", color=title_colour, va="top")
    ax.text(x + 2, y + h - 6.3, "\n".join(lines), fontsize=9.6, color=MUTED, va="top", linespacing=1.45)


def arrow(ax, start, end, label="", colour=MUTED, rad=0.0, label_at=0.5, offset=(0, 1.4), style="-|>"):
    ax.add_patch(FancyArrowPatch(start, end, arrowstyle=style, mutation_scale=14, color=colour, linewidth=1.5,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=2, shrinkB=2))
    if label:
        x = start[0] + (end[0] - start[0]) * label_at + offset[0]
        y = start[1] + (end[1] - start[1]) * label_at + offset[1]
        ax.text(x, y, label, fontsize=8.8, color=colour, ha="center", va="bottom",
                bbox={"facecolor": WHITE, "edgecolor": "none", "pad": 1.2})


def column_title(ax, x, text):
    ax.text(x, 86.5, text.upper(), fontsize=10, fontweight="bold", color=BLUE, va="bottom")


def draw() -> None:
    plt.rcParams["font.family"] = FONT
    plt.rcParams["svg.hashsalt"] = "telco-hub"   # fixed element ids, so rebuilds are identical
    fig, ax = plt.subplots(figsize=(16, 9))
    ax.set_xlim(0, 160)
    ax.set_ylim(0, 90)
    ax.axis("off")
    fig.patch.set_facecolor(WHITE)

    # 1. Source
    column_title(ax, 3, "1  Simulated source")
    box(ax, 3, 57, 30, 27, "Python generator", [
        "generator/",
        "24 months, Dec 2024 to Nov 2026",
        "15,000 customers, 60 account",
        "managers, 1.2 million rows",
        "Planted events and messy",
        "raw copies, fixed seed",
    ])
    box(ax, 3, 24, 30, 22, "Raw files", [
        "data/raw/  (not in Git)",
        "197 CSV files by month",
        "Manifest: row counts,",
        "SHA-256, known defects",
    ], fill=PANEL, edge=PANEL)
    arrow(ax, (18, 57), (18, 46))

    # 2. Snowflake
    column_title(ax, 44, "2  Snowflake warehouse, TELCO_DB")
    ax.add_patch(FancyBboxPatch((42, 6), 52, 78, boxstyle="round,pad=0,rounding_size=1.6",
                                facecolor=SNOW, edgecolor=SNOW))
    layers = [
        (66, "RAW", ["Files exactly as delivered, all text", "Row counts reconciled to the manifest"]),
        (48, "CLEAN", ["Typed, de-duplicated views", "61 data quality checks per run"]),
        (27, "MART", ["Star schema: 7 dimensions, 6 facts", "KPI views with ROLLUP, commission,",
                      "campaign results, monthly MERGE"]),
        (8, "ML", ["Churn scores, cross-sell list,", "sales forecast, load log"]),
    ]
    for y, name, lines in layers:
        height = 17 if name == "MART" else 14
        box(ax, 46, y, 44, height, name, lines, edge=BLUE if name != "ML" else ORANGE,
            title_colour=BLUE if name != "ML" else ORANGE)
    arrow(ax, (68, 66), (68, 62))
    arrow(ax, (68, 48), (68, 44))
    arrow(ax, (33, 35), (46, 73))
    ax.text(37.6, 49, "load_raw.py\nPUT + COPY", fontsize=8.8, color=MUTED, ha="center", va="center",
            bbox={"facecolor": WHITE, "edgecolor": "none", "pad": 1.2})

    # 3. Consumers
    column_title(ax, 106, "3  Reporting and analysis")
    box(ax, 106, 66, 51, 18, "Power BI report", [
        "7 pages: targets, hierarchy drill-down, account",
        "manager scorecard, commission, campaign, churn",
        "and collections, predictions",
    ])
    box(ax, 106, 45, 51, 16, "Excel", [
        "Commission calculator, reconciled to SQL",
        "for all 1,440 account manager months;",
        "sales tracker with PivotTables and slicers",
    ])
    box(ax, 106, 24, 51, 16, "Python notebooks", [
        "Exploration, revenue drop, churn and",
        "cross-sell models, sales forecast,",
        "real-data check on IBM's churn sample",
    ])
    box(ax, 106, 6, 51, 13, "Business reports", [
        "Weekly review, monthly pack (PowerPoint),",
        "campaign email, ad-hoc request log",
    ])

    arrow(ax, (90, 38), (106, 73), "MART and ML tables\nImport, key-pair sign-in", label_at=0.62,
          offset=(-1, 0.8))
    arrow(ax, (90, 35), (106, 52), "export_marts.py\nsummary CSVs", label_at=0.55, offset=(-1, 0.6))
    arrow(ax, (90, 31), (106, 32), "cached reads", label_at=0.5, offset=(0, 0.6))
    arrow(ax, (106, 27), (90, 15), "write_predictions.py", colour=ORANGE, label_at=0.5, offset=(2, 0.4))
    arrow(ax, (90, 11), (106, 12), "build_reports.py", label_at=0.5, offset=(0, 0.6))

    ax.text(3, 13.5, "Parquet backup of every mart\n(export_marts.py): notebooks and\nreports fall back to it when\nSnowflake is not available",
            fontsize=9, color=MUTED, va="top", linespacing=1.4)
    ax.text(3, 2, "All data is simulated. NexaTel Lanka is a fictional company.", fontsize=9, color=MUTED)

    out = PROJECT_ROOT / "docs"
    fig.savefig(out / "architecture.png", dpi=110, bbox_inches="tight", facecolor=WHITE)
    # No embedded date, so redrawing an unchanged diagram gives an identical file.
    fig.savefig(out / "architecture.svg", bbox_inches="tight", facecolor=WHITE, metadata={"Date": None})
    plt.close(fig)


if __name__ == "__main__":
    draw()
    print("Wrote docs/architecture.png and docs/architecture.svg")
