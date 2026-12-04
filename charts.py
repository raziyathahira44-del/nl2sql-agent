"""Turn query results into a DataFrame and pick a sensible chart automatically."""
import re
from datetime import date, datetime
from decimal import Decimal

import pandas as pd
import plotly.express as px

DATE_LIKE = re.compile(r"^\d{4}-\d{2}(-\d{2})?$|^\d{4}-Q[1-4]$")


def to_frame(columns: list[str], rows: list[tuple]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=columns)
    for col in df.columns:
        values = df[col].dropna()
        if len(values) and all(isinstance(v, (Decimal, int, float)) for v in values):
            df[col] = df[col].astype(float)          # MySQL DECIMAL -> float
        elif len(values) and all(isinstance(v, (date, datetime)) for v in values):
            df[col] = df[col].astype(str)
    return df


def pick_chart(df: pd.DataFrame):
    """Line chart for time series, bar chart for categories, nothing for single values."""
    if df.empty or df.shape[1] < 2 or len(df) < 2:
        return None
    x = df.columns[0]
    numeric = [c for c in df.columns[1:] if pd.api.types.is_numeric_dtype(df[c])]
    if not numeric:
        return None
    y = numeric[0]
    first_values = df[x].astype(str)
    is_time = (
        bool(first_values.str.match(DATE_LIKE).all())
        or any(w in str(x).lower() for w in ("month", "date", "day", "week", "year", "quarter"))
    )
    if is_time:
        return px.line(df, x=x, y=y, markers=True, title=f"{y} by {x}")
    if len(df) > 30:
        return None   # too many categories to read as bars
    return px.bar(df, x=x, y=y, title=f"{y} by {x}")
