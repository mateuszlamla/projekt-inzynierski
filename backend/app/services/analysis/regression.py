from typing import Any

import numpy as np
import polars as pl

from app.exceptions import InvalidRequestError
from app.services.analysis.common import (
    ALPHA,
    finite,
    format_interval,
    format_p,
    format_precise,
    load_library,
    metric,
    number_or_none,
    p_text,
    require_columns,
    table,
)
from app.services.charts.rendering import render_regression_png
from app.services.formatting import format_number

# Poniżej tej liczebności wartości p zależą od założenia o normalnym rozkładzie reszt
SMALL_SAMPLE = 30


def _equation(x_col: str, y_col: str, slope: float, intercept: float) -> str:
    intercept_text = format_number(abs(intercept))
    # Wyraz wolny bliski zera po zaokrągleniu zapisujemy jako "+ 0", a nie "− 0"
    sign = "−" if intercept < 0 and intercept_text != "0" else "+"
    return f"{y_col} = {format_precise(slope)} · {x_col} {sign} {intercept_text}"


def _interpret(x_col: str, y_col: str, slope: float, p: float | None, r2: float) -> str:
    share = f"Model wyjaśnia {format_number(r2 * 100, 1)}% zmienności kolumny {y_col}."
    if p is None:
        return f"{share} Za mało danych, żeby ocenić istotność zależności."
    if p >= ALPHA:
        return (
            f"Nie wykazano istotnej zależności liniowej {y_col} od {x_col} "
            f"({p_text(p)}, poziom istotności 0,05). {share}"
        )
    change = "wzrostem" if slope > 0 else "spadkiem"
    return (
        f"Wzrost {x_col} o 1 wiąże się średnio ze {change} {y_col} "
        f"o {format_precise(abs(slope))}. Zależność jest istotna statystycznie "
        f"({p_text(p)}, poziom istotności 0,05). {share} "
        "Zależność nie oznacza związku przyczynowego."
    )


def linear_regression(lf: pl.LazyFrame, x_col: str, y_col: str) -> dict[str, Any]:
    """
    Regresja liniowa y = a * x + b metodą najmniejszych kwadratów (statsmodels OLS)
    z błędami standardowymi, testami t współczynników i 95% przedziałami ufności.
    Wartości nieliczbowe i braki są pomijane.
    """
    require_columns(lf.collect_schema(), [x_col, y_col])
    if x_col == y_col:
        raise InvalidRequestError("Cecha X i zmienna objaśniana Y muszą być różnymi kolumnami.")

    subset = lf.select([finite(x_col), finite(y_col)]).drop_nulls().collect()
    if len(subset) < 2:
        raise InvalidRequestError("Za mało danych do regresji")

    x, y = subset[x_col].to_numpy(), subset[y_col].to_numpy()
    for col, values in ((x_col, x), (y_col, y)):
        if np.ptp(values) == 0:
            raise InvalidRequestError(f"Kolumna {col} ma stałą wartość, regresja nie jest możliwa.")

    ols = load_library("statsmodels.regression.linear_model").OLS
    # Model jest uczony na wycentrowanym x, bo duże wartości (np. znaczniki czasu) psują
    # dokładność obliczeń. Wiersze `original` przeliczają wynik na wyraz wolny i nachylenie.
    x_mean = x.mean()
    original = np.array([[1.0, -x_mean], [0.0, 1.0]])
    # Dwa punkty wyznaczają prostą dokładnie i nie zostają stopnie swobody na testy
    can_test = len(subset) > 2
    with np.errstate(divide="ignore", invalid="ignore"):
        fit = ols(y, np.column_stack([np.ones_like(x), x - x_mean])).fit()
        r2 = float(fit.rsquared)
        intercept, slope = (float(v) for v in original @ fit.params)
        std_errors: list[float | None] = [None, None]
        p_values: list[float | None] = [None, None]
        intervals: list[list[float | None]] = [[None, None], [None, None]]
        if can_test:
            test = fit.t_test(original)
            std_errors = [number_or_none(v) for v in test.sd.ravel()]
            p_values = [number_or_none(v) for v in test.pvalue.ravel()]
            intervals = [[number_or_none(v) for v in row] for row in test.conf_int(alpha=ALPHA)]

    warnings = []
    if can_test and len(subset) < SMALL_SAMPLE:
        warnings.append(
            f"Mała próba (N = {len(subset)}): wartości p i przedziały ufności są wiarygodne "
            "tylko wtedy, gdy reszty modelu mają rozkład zbliżony do normalnego."
        )

    equation = _equation(x_col, y_col, slope, intercept)
    return {
        "slope": slope,
        "intercept": intercept,
        "r2_score": r2,
        "slope_std_error": std_errors[1],
        "intercept_std_error": std_errors[0],
        "slope_p_value": p_values[1],
        "intercept_p_value": p_values[0],
        "slope_ci": intervals[1],
        "intercept_ci": intervals[0],
        "formula": equation,
        "samples_count": len(subset),
        "interpretation": _interpret(x_col, y_col, slope, p_values[1], r2),
        "metrics": [
            {"label": "Równanie", "value": equation},
            metric("Współczynnik determinacji R²", r2),
            metric("Liczba obserwacji", len(subset)),
        ],
        "tables": [
            table(
                "Współczynniki modelu",
                ["Składnik", "Wartość", "Błąd std.", "p", "95% przedział ufności"],
                [
                    [
                        name,
                        format_precise(value),
                        format_precise(std_errors[i]),
                        format_p(p_values[i]),
                        format_interval(*intervals[i]),
                    ]
                    for name, value, i in (
                        (f"Nachylenie ({x_col})", slope, 1),
                        ("Wyraz wolny", intercept, 0),
                    )
                ],
            )
        ],
        "warnings": warnings,
        "image": render_regression_png(x, y, slope * x + intercept, x_col, y_col, r2),
    }
