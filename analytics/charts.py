"""One chart style for every notebook: recessive grid and axes, thin marks, fixed colours.

Colours follow the entity, not its position in a chart: a product keeps its
colour everywhere. The four series colours were checked as a set: every pair is
at least 15 apart (OKLab x100) for normal vision and at least 8 apart under
protan, deutan and tritan simulation. Orange and aqua are under 3:1 contrast on
white, so charts label series directly instead of relying on colour alone.
"""

from __future__ import annotations

import matplotlib.dates as mdates
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import pandas as pd

INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
MUTED = "#a9afb7"  # context series: baselines, "everything else"
BLUE, ORANGE, AQUA, PURPLE = "#257de0", "#f47230", "#00b894", "#7a3fb0"
SERIES = [BLUE, ORANGE, AQUA, PURPLE]
PRODUCT_COLOURS = {"BFIB": BLUE, "BWBB": ORANGE, "BTV": AQUA, "CMOB": PURPLE}
# Status colours are only for good/bad judgements, never for a series.
GOOD, BAD = "#008a17", "#d93a3b"


def use_style() -> None:
    plt.rcParams.update({
        "figure.facecolor": "white", "axes.facecolor": "white", "figure.dpi": 110,
        "font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 10,
        "axes.edgecolor": AXIS, "axes.labelcolor": INK_2, "axes.titlecolor": INK,
        "axes.titlesize": 12, "axes.titlelocation": "left", "axes.titlepad": 12,
        "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8,
        "xtick.color": INK_2, "ytick.color": INK_2, "ytick.left": False,
        "lines.linewidth": 2, "legend.frameon": False, "legend.labelcolor": INK_2,
        "axes.axisbelow": True,
    })


def month_axis(ax: plt.Axes, every: tuple[int, ...] = (1, 4, 7, 10)) -> None:
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=list(every)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))


def mark_event(ax: plt.Axes, day: str, text: str) -> None:
    """Dashed line and a short label where a known event starts."""
    ax.axvline(pd.Timestamp(day), color=AXIS, linestyle="--", linewidth=1)
    ax.annotate(text, (pd.Timestamp(day), 1), xycoords=("data", "axes fraction"),
                xytext=(-4, -2), textcoords="offset points", ha="right", va="top",
                color=INK_2, fontsize=9)


def label_line_end(ax: plt.Axes, series: pd.Series, text: str, colour: str, dy: float = 0) -> None:
    """Name a line at its last point, so identity does not depend on colour."""
    ax.annotate(text, (series.index[-1], series.iloc[-1]), xytext=(6, dy), textcoords="offset points",
                va="center", color=colour, fontsize=9, fontweight="semibold")


def millions(ax: plt.Axes, axis: str = "y") -> None:
    """Show an axis in millions, e.g. 600 for 600,000,000."""
    formatter = mticker.FuncFormatter(lambda value, _: f"{value / 1e6:,.0f}")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(formatter)


def points(ax: plt.Axes, axis: str = "y") -> None:
    """Show a difference in percentage points with its sign, e.g. +5 and -5."""
    formatter = mticker.FuncFormatter(lambda value, _: f"{value:+.0f}" if value else "0")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(formatter)


def legend_patches(ax: plt.Axes, entries: dict[str, str], **kwargs) -> None:
    """A legend of coloured squares, for charts whose bars are coloured individually."""
    handles = [mpatches.Patch(color=colour, label=label) for label, colour in entries.items()]
    ax.legend(handles=handles, **kwargs)


def percent(ax: plt.Axes, axis: str = "y", decimals: int = 0) -> None:
    """Show an axis whose values are already percentages, e.g. 12.5 as 12.5%."""
    formatter = mticker.FuncFormatter(lambda value, _: f"{value:.{decimals}f}%")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(formatter)
