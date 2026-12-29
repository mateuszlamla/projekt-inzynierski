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
# Tyle punktów najwyżej rysujemy. Większe zbiory reprezentuje losowa próba
MAX_PLOT_POINTS = 10_000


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


def _stream(data: pl.LazyFrame, **exprs: pl.Expr) -> dict[str, Any]:
    """Agregaty liczone partiami, bez wczytywania całych kolumn do pamięci."""
    return data.select(**exprs).collect(engine="streaming").row(0, named=True)


def _fit(data: pl.LazyFrame, x_col: str, y_col: str) -> dict[str, Any]:
    """
    Dopasowanie prostej z samych sum, w trzech przejściach przez dane (kolumny x i y).

    Sumy liczone są na wartościach pomniejszonych o średnią, bo przy dużych liczbach
    (np. znacznikach czasu) odejmowanie wielkich sum kwadratów psuje dokładność.
    """
    x, y = pl.col("x"), pl.col("y")
    base = _stream(
        data,
        n=pl.len(),
        x_mean=x.mean(),
        y_mean=y.mean(),
        x_min=x.min(),
        x_max=x.max(),
        y_min=y.min(),
        y_max=y.max(),
    )
    n = base["n"]
    if n < 2:
        raise InvalidRequestError("Za mało danych do regresji")
    for col, low, high in ((x_col, "x_min", "x_max"), (y_col, "y_min", "y_max")):
        if base[low] == base[high]:
            raise InvalidRequestError(f"Kolumna {col} ma stałą wartość, regresja nie jest możliwa.")

    dx, dy = x - base["x_mean"], y - base["y_mean"]
    sums = _stream(
        data, dx=dx.sum(), dy=dy.sum(), xx=(dx * dx).sum(), xy=(dx * dy).sum(), yy=(dy * dy).sum()
    )
    # Średnia ma błąd zaokrąglenia, więc odchylenia nie sumują się dokładnie do zera
    dx_mean, dy_mean = sums["dx"] / n, sums["dy"] / n
    s_xx = sums["xx"] - n * dx_mean**2
    s_xy = sums["xy"] - n * dx_mean * dy_mean
    s_yy = sums["yy"] - n * dy_mean**2
    slope = s_xy / s_xx

    # Osobne przejście zamiast wzoru s_yy - slope * s_xy, niedokładnego przy R² bliskim 1
    residual = (dy - dy_mean) - slope * (dx - dx_mean)
    s_res = _stream(data, value=(residual * residual).sum())["value"]

    x_mean = base["x_mean"] + dx_mean
    return {
        "n": n,
        "slope": slope,
        "intercept": base["y_mean"] + dy_mean - slope * x_mean,
        "r2": 1 - s_res / s_yy,
        "x_mean": x_mean,
        "x_range": (base["x_min"], base["x_max"]),
        "s_xx": s_xx,
        "s_res": s_res,
    }


def _inference(fit: dict[str, Any]) -> tuple[list, list, list]:
    """Błędy standardowe, wartości p i przedziały ufności: [wyraz wolny, nachylenie]."""
    degrees = fit["n"] - 2
    if degrees < 1:
        # Dwa punkty wyznaczają prostą dokładnie i nie zostają stopnie swobody na testy
        return [None, None], [None, None], [[None, None], [None, None]]

    t = load_library("scipy.stats").t
    values = np.array([fit["intercept"], fit["slope"]])
    variance = fit["s_res"] / degrees
    errors = np.sqrt(
        variance * np.array([1 / fit["n"] + fit["x_mean"] ** 2 / fit["s_xx"], 1 / fit["s_xx"]])
    )
    # Przy idealnym dopasowaniu błąd wynosi 0
    with np.errstate(divide="ignore", invalid="ignore"):
        p_values = 2 * t.sf(np.abs(values / errors), degrees)
    margins = t.ppf(1 - ALPHA / 2, degrees) * errors
    return (
        [number_or_none(v) for v in errors],
        [number_or_none(v) for v in p_values],
        [
            [number_or_none(v - m), number_or_none(v + m)]
            for v, m in zip(values, margins, strict=True)
        ],
    )


def _plot(data: pl.LazyFrame, fit: dict[str, Any], x_col: str, y_col: str) -> str:
    """Wykres punktów z prostą. Próba jest losowa, ale taka sama przy każdym uruchomieniu."""
    sampled = fit["n"] > MAX_PLOT_POINTS
    if sampled:
        share = MAX_PLOT_POINTS / fit["n"]
        row_hash = pl.col("row").hash(seed=0)
        data = data.with_row_index("row").filter(row_hash < int(share * 2**64)).select("x", "y")
    points = data.collect(engine="streaming")
    line_x = np.array(fit["x_range"])
    return render_regression_png(
        points["x"].to_numpy(),
        points["y"].to_numpy(),
        line_x,
        fit["slope"] * line_x + fit["intercept"],
        x_col,
        y_col,
        fit["r2"],
        points_label="Dane (losowa próba)" if sampled else "Dane",
    )


def linear_regression(lf: pl.LazyFrame, x_col: str, y_col: str) -> dict[str, Any]:
    """
    Regresja liniowa y = a * x + b metodą najmniejszych kwadratów z błędami standardowymi,
    testami t współczynników i 95% przedziałami ufności. Wartości nieliczbowe i braki
    są pomijane.
    """
    require_columns(lf.collect_schema(), [x_col, y_col])
    if x_col == y_col:
        raise InvalidRequestError("Cecha X i zmienna objaśniana Y muszą być różnymi kolumnami.")

    data = lf.select(finite(x_col).alias("x"), finite(y_col).alias("y")).drop_nulls()
    fit = _fit(data, x_col, y_col)
    n, slope, intercept, r2 = fit["n"], fit["slope"], fit["intercept"], fit["r2"]
    std_errors, p_values, intervals = _inference(fit)

    warnings = []
    if 2 < n < SMALL_SAMPLE:
        warnings.append(
            f"Mała próba (N = {n}): wartości p i przedziały ufności są wiarygodne "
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
        "samples_count": n,
        "interpretation": _interpret(x_col, y_col, slope, p_values[1], r2),
        "metrics": [
            {"label": "Równanie", "value": equation},
            metric("Współczynnik determinacji R²", r2),
            metric("Liczba obserwacji", n),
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
        "image": _plot(data, fit, x_col, y_col),
    }
