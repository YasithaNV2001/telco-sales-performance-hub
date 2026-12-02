"""Readable tables in notebooks: numbers formatted as text, columns renamed."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

Formatter = str | Callable[[float], str]


def formatted(frame: pd.DataFrame | pd.Series, formats: dict[str, Formatter] | Formatter,
              names: dict[str, str] | None = None) -> pd.DataFrame:
    """Format columns for display, e.g. formatted(df, {"revenue": "{:,.0f}", "share": "{:.1f}%"}).

    A single format applies to every column. Missing values show as blanks.
    """
    table = frame.to_frame() if isinstance(frame, pd.Series) else frame.copy()
    if not isinstance(formats, dict):
        formats = {column: formats for column in table.columns}
    for column, fmt in formats.items():
        apply = fmt.format if isinstance(fmt, str) else fmt
        table[column] = table[column].map(lambda value: "" if pd.isna(value) else apply(value))
    return table.rename(columns=names or {})


def millions(value: float) -> str:
    """LKR amount in millions with two decimals, e.g. 616.36."""
    return f"{value / 1e6:,.2f}"


def thousands(value: float) -> str:
    """LKR amount in thousands, e.g. -207 for -207,000."""
    return f"{value / 1e3:,.0f}"
