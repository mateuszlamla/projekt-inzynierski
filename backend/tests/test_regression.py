import json

import numpy as np
import polars as pl
import pytest
from scipy import stats

from app.exceptions import InvalidRequestError
from app.services.analysis import regression
from app.services.analysis.regression import MAX_PLOT_POINTS, linear_regression


def _frame(x, y) -> pl.LazyFrame:
    return pl.DataFrame({"x": x, "y": y}).lazy()


@pytest.fixture
def noisy():
    rng = np.random.default_rng(7)
    x = rng.uniform(0, 10, 60)
    return x, 3 * x - 5 + rng.normal(0, 4, 60)


# Drugi przypadek: x rzędu znaczników czasu w milisekundach
@pytest.mark.parametrize("shift", [0, 1.7e12])
def test_inference_matches_scipy(noisy, shift):
    x, y = noisy
    x = x * (1e9 if shift else 1) + shift
    result = linear_regression(_frame(x, y), "x", "y")

    expected = stats.linregress(x, y)
    margin = stats.t.ppf(0.975, len(x) - 2)
    assert result["slope"] == pytest.approx(expected.slope)
    assert result["intercept"] == pytest.approx(expected.intercept)
    assert result["r2_score"] == pytest.approx(expected.rvalue**2)
    assert result["slope_std_error"] == pytest.approx(expected.stderr)
    assert result["intercept_std_error"] == pytest.approx(expected.intercept_stderr)
    assert result["slope_p_value"] == pytest.approx(expected.pvalue)
    assert result["slope_ci"] == pytest.approx(
        [expected.slope - margin * expected.stderr, expected.slope + margin * expected.stderr]
    )
    assert result["warnings"] == []


def test_significant_result_is_interpreted(noisy):
    result = linear_regression(_frame(*noisy), "x", "y")

    assert "Wzrost x o 1 wiąże się średnio ze wzrostem y" in result["interpretation"]
    assert "istotna statystycznie (p < 0,001" in result["interpretation"]
    assert result["tables"][0]["rows"][0][3] == "< 0,001"


def test_insignificant_result_is_interpreted():
    result = linear_regression(_frame([1, 2, 3, 4, 5], [2, 5, 1, 4, 3]), "x", "y")

    assert result["slope_p_value"] > 0.05
    assert result["interpretation"].startswith("Nie wykazano istotnej zależności")
    assert "Mała próba (N = 5)" in result["warnings"][0]


def test_two_points_have_no_inference():
    result = linear_regression(_frame([1, 2], [5, 3]), "x", "y")

    assert result["formula"] == "y = -2 · x + 7"
    assert result["slope_p_value"] is None
    assert result["slope_ci"] == [None, None]
    assert "Za mało danych, żeby ocenić istotność" in result["interpretation"]
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize(
    ("x", "y", "x_col", "message"),
    [
        ([1, 1, 1], [1, 2, 3], "x", "Kolumna x ma stałą"),
        ([1, 2, 3], [4, 4, 4], "x", "Kolumna y ma stałą"),
        ([1, 2, 3], [1, 2, 3], "y", "różnymi kolumnami"),
        ([1, None, 3], [None, 2, 3], "x", "Za mało danych"),
    ],
)
def test_invalid_input(x, y, x_col, message):
    with pytest.raises(InvalidRequestError, match=message):
        linear_regression(_frame(x, y), x_col, "y")


def test_small_slope_is_not_rounded_to_zero():
    result = linear_regression(_frame([10_000, 20_000, 30_000], [1.0, 5.13, 9.2]), "x", "y")

    assert "0,00041" in result["formula"]
    assert result["tables"][0]["rows"][0][1] == "0,00041"


def test_almost_perfect_fit_keeps_precise_errors():
    rng = np.random.default_rng(1)
    x = rng.uniform(0, 1000, 500)
    y = 2 * x + rng.normal(0, 1e-5, 500)

    result = linear_regression(_frame(x, y), "x", "y")

    # SciPy liczy tu błąd ze wzoru 1 - r², niedokładnego dla r bliskiego 1, więc wzorcem są reszty
    residuals = y - np.polyval(np.polyfit(x, y, 1), x)
    expected = np.sqrt(np.sum(residuals**2) / 498 / np.sum((x - x.mean()) ** 2))
    assert result["slope_std_error"] == pytest.approx(expected, rel=1e-3)


@pytest.mark.parametrize("rows", [MAX_PLOT_POINTS, 11_000, 200_000])
def test_large_dataset_is_fully_computed_but_plotted_from_sample(monkeypatch, rows):
    plots = []

    def fake_plot(x, y, line_x, line_y, *args, points_label):
        plots.append((len(x), points_label, line_x.tolist()))
        return "obraz"

    monkeypatch.setattr(regression, "render_regression_png", fake_plot)
    x = np.arange(rows, dtype=float)
    y = 3 * x + np.random.default_rng(0).normal(0, 50, rows)

    result = linear_regression(_frame(x, y), "x", "y")
    linear_regression(_frame(x, y), "x", "y")

    assert result["samples_count"] == rows
    assert result["slope"] == pytest.approx(stats.linregress(x, y).slope)
    points, label, line_x = plots[0]
    assert points == pytest.approx(MAX_PLOT_POINTS, rel=0.05)
    assert label == ("Dane" if rows == MAX_PLOT_POINTS else "Dane (losowa próba)")
    assert line_x == [0, rows - 1]
    assert plots[1] == plots[0]
