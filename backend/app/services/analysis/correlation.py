from typing import Any

import numpy as np
import polars as pl

from app.exceptions import InvalidRequestError
from app.services.analysis.common import (
    ALPHA,
    finite,
    format_p,
    load_library,
    metric,
    number_or_none,
    p_text,
    resolve_numeric_columns,
    table,
)
from app.services.analysis.plots import correlation_heatmap
from app.services.formatting import format_number

MIN_PAIRS = 3
MAX_COLUMNS = 20
TOP_PAIRS = 10
# Tyle rang naraz wchodzi do sum w korelacji Spearmana, żeby nie tworzyć kopii całych kolumn
RANK_CHUNK = 1_000_000
METHODS = {"pearson": "Pearsona", "spearman": "Spearmana"}


def strength(r: float) -> str:
    """Siła zależności według progów Cohena (0,1 / 0,3 / 0,5)."""
    r = abs(r)
    if r < 0.1:
        return "znikoma"
    if r < 0.3:
        return "słaba"
    if r < 0.5:
        return "umiarkowana"
    return "silna"


def _interpret(pairs: list[dict], method: str) -> str:
    best = pairs[0]
    significant = sum(1 for p in pairs if p["p_value"] < ALPHA)
    kind = "liniowa" if method == "pearson" else "monotoniczna"
    direction = "dodatnia" if best["r"] >= 0 else "ujemna"
    return (
        f"Najsilniejsza zależność {kind} łączy kolumny {best['x']} i {best['y']}: "
        f"{strength(best['r'])}, {direction} (r = {format_number(best['r'])}, "
        f"{p_text(best['p_value'])}). "
        f"Istotne statystycznie na poziomie 0,05 pary: {significant} z {len(pairs)}. "
        "Korelacja nie oznacza związku przyczynowego."
    )


def _pearson(data: np.ndarray, i: int, j: int, stats) -> tuple[float, float, int] | None:
    xy = data[~np.isnan(data[:, [i, j]]).any(axis=1)][:, [i, j]]
    # Dla stałej kolumny współczynnik korelacji nie istnieje (dzielenie przez zero)
    if len(xy) < MIN_PAIRS or np.ptp(xy[:, 0]) == 0 or np.ptp(xy[:, 1]) == 0:
        return None
    result = stats.pearsonr(xy[:, 0], xy[:, 1])
    return result.statistic, result.pvalue, len(xy)


def _spearman(lf: pl.LazyFrame, x: str, y: str, stats) -> tuple[float, float, int] | None:
    """
    To samo co scipy.stats.spearmanr, ale przy dużo mniejszym zużyciu pamięci: wczytywane
    są tylko dwie kolumny, a korelacja Pearsona rang powstaje z sum liczonych po kawałku.
    """
    data = lf.select(finite(x), finite(y)).drop_nulls().collect(engine="streaming")
    n = data.height
    if n < MIN_PAIRS:
        return None
    # drop_in_place zwalnia wartości kolumny od razu po nadaniu im rang
    rank_x = data.drop_in_place(x).rank().to_numpy()
    rank_y = data.drop_in_place(y).rank().to_numpy()

    mean = (n + 1) / 2  # remisy dostają średnią rangę, więc średnia rang się nie zmienia
    s_xx = s_yy = s_xy = np.float64(0)
    for start in range(0, n, RANK_CHUNK):
        dx = rank_x[start : start + RANK_CHUNK] - mean
        dy = rank_y[start : start + RANK_CHUNK] - mean
        s_xx += dx @ dx
        s_yy += dy @ dy
        s_xy += dx @ dy
    if s_xx == 0 or s_yy == 0:  # stała kolumna: wszystkie rangi są równe
        return None

    r = np.clip(s_xy / np.sqrt(s_xx) / np.sqrt(s_yy), -1, 1)
    # Przy r = ±1 statystyka t jest nieskończona, a p równe 0
    with np.errstate(divide="ignore"):
        t = r * np.sqrt((n - 2) / ((1 - r) * (1 + r)))
    return r, 2 * stats.t.sf(abs(t), n - 2), n


def correlations(
    lf: pl.LazyFrame, columns: list[str] | None = None, method: str = "pearson"
) -> dict[str, Any]:
    """
    Macierz korelacji Pearsona (zależność liniowa) lub Spearmana (monotoniczna, na rangach).
    Każda para liczona jest na wierszach, w których obie wartości są obecne.
    """
    columns = resolve_numeric_columns(lf, columns)
    if len(columns) < 2:
        raise InvalidRequestError("Korelacja wymaga co najmniej dwóch kolumn liczbowych.")
    if len(columns) > MAX_COLUMNS:
        raise InvalidRequestError(f"Wybierz najwyżej {MAX_COLUMNS} kolumn (jest {len(columns)}).")

    stats = load_library("scipy.stats")
    if method == "pearson":
        data = lf.select([finite(c) for c in columns]).collect().to_numpy()

    size = len(columns)
    matrix: list[list[float | None]] = [
        [1.0 if i == j else None for j in range(size)] for i in range(size)
    ]
    pairs, skipped = [], []
    for i in range(size):
        for j in range(i + 1, size):
            if method == "pearson":
                result = _pearson(data, i, j, stats)
            else:
                result = _spearman(lf, columns[i], columns[j], stats)
            if result is None:
                skipped.append(f"{columns[i]} i {columns[j]}")
                continue
            r, p, n = number_or_none(result[0]), number_or_none(result[1]), result[2]
            if r is None or p is None:
                skipped.append(f"{columns[i]} i {columns[j]}")
                continue
            matrix[i][j] = matrix[j][i] = r
            pairs.append({"x": columns[i], "y": columns[j], "r": r, "p_value": p, "n": n})
    if not pairs:
        raise InvalidRequestError(
            "Nie można policzyć korelacji: za mało wspólnych wartości albo kolumny są stałe."
        )
    pairs.sort(key=lambda pair: abs(pair["r"]), reverse=True)

    warnings = []
    if skipped:
        warnings.append(
            f"Pominięte pary (za mało danych lub stała kolumna): {len(skipped)}, np. {skipped[0]}."
        )
    if len(pairs) > 1:
        warnings.append(
            "Wartości p nie są skorygowane o liczbę porównań: przy wielu parach część wyników "
            "może być istotna przypadkiem."
        )

    title = "Najsilniejsze zależności" if len(pairs) > TOP_PAIRS else "Pary kolumn"
    return {
        "analysis": "correlation",
        "method": method,
        "columns": columns,
        "matrix": matrix,
        "pairs": pairs,
        "interpretation": _interpret(pairs, method),
        "metrics": [
            {"label": "Metoda", "value": f"Korelacja {METHODS[method]}"},
            metric("Liczba kolumn", size),
            metric("Liczba par", len(pairs)),
        ],
        "tables": [
            table(
                title,
                ["Para", "r", "p", "N", "Siła"],
                [
                    [
                        f"{p['x']} – {p['y']}",
                        p["r"],
                        format_p(p["p_value"]),
                        p["n"],
                        strength(p["r"]),
                    ]
                    for p in pairs[:TOP_PAIRS]
                ],
            )
        ],
        "warnings": warnings,
        "image": correlation_heatmap(columns, matrix),
    }
