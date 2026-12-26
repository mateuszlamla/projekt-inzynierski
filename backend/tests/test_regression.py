import json

import numpy as np
import polars as pl
import pytest
from scipy import stats

from app.exceptions import InvalidRequestError
from app.services.analysis.regression import linear_regression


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
