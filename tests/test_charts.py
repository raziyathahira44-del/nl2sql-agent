"""Automatic chart choice: line for time series, bar for categories, nothing otherwise."""
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

import charts


@pytest.fixture
def chart_calls(monkeypatch):
    """Record which Plotly chart function pick_chart calls, without drawing anything."""
    calls = []

    class FakePx:
        @staticmethod
        def line(df, **kwargs):
            calls.append(("line", kwargs))
            return "line-figure"

        @staticmethod
        def bar(df, **kwargs):
            calls.append(("bar", kwargs))
            return "bar-figure"

    monkeypatch.setattr(charts, "px", FakePx)
    return calls


def test_to_frame_converts_decimal_and_dates():
    df = charts.to_frame(["day", "revenue"], [(date(2026, 1, 1), Decimal("10.50")),
                                              (date(2026, 1, 2), Decimal("3.25"))])
    assert df["revenue"].tolist() == [10.5, 3.25]
    assert pd.api.types.is_float_dtype(df["revenue"])
    assert df["day"].tolist() == ["2026-01-01", "2026-01-02"]


def test_line_chart_for_monthly_series(chart_calls):
    df = pd.DataFrame({"month": ["2026-01", "2026-02", "2026-03"], "revenue": [1.0, 2.0, 3.0]})
    assert charts.pick_chart(df) == "line-figure"
    assert chart_calls[0][1]["x"] == "month"


def test_line_chart_for_quarter_labels(chart_calls):
    df = pd.DataFrame({"period": ["2026-Q1", "2026-Q2"], "orders": [10, 12]})
    assert charts.pick_chart(df) == "line-figure"


def test_bar_chart_for_categories(chart_calls):
    df = pd.DataFrame({"category": ["Books", "Toys", "Phones"], "revenue": [5.0, 7.0, 9.0]})
    assert charts.pick_chart(df) == "bar-figure"
    assert chart_calls[0][1]["y"] == "revenue"


def test_no_chart_for_too_many_categories(chart_calls):
    df = pd.DataFrame({"product": [f"p{i}" for i in range(31)], "units": list(range(31))})
    assert charts.pick_chart(df) is None


@pytest.mark.parametrize("df", [
    pd.DataFrame(),                                              # empty
    pd.DataFrame({"total": [5.0]}),                              # single column
    pd.DataFrame({"category": ["Books"], "revenue": [1.0]}),     # single row
    pd.DataFrame({"name": ["a", "b"], "city": ["x", "y"]}),      # nothing numeric
])
def test_no_chart_when_not_meaningful(df, chart_calls):
    assert charts.pick_chart(df) is None
    assert chart_calls == []
