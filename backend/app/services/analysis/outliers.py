from typing import Any

import polars as pl

from app.exceptions import InvalidRequestError
from app.services.analysis.common import (
    finite,
    format_precise,
    metric,
    resolve_numeric_columns,
    table,
)
from app.services.analysis.plots import outlier_share_bars
from app.services.formatting import format_number

DEFAULT_THRESHOLDS = {"iqr": 1.5, "zscore": 3.0}
# Tyle numerów wierszy na kolumnę zwraca API; liczba odstających jest zawsze pełna
MAX_ROW_INDICES = 1000
MAX_COLUMNS = 30


def _bounds(lf: pl.LazyFrame, columns: list[str], method: str, threshold: float) -> list[tuple]:
    """Granice (dolna, górna) wartości typowych dla każdej kolumny; None, gdy nie ma danych."""
    exprs = []
    for i, col in enumerate(columns):
        value = finite(col)
        if method == "iqr":
            q1 = value.quantile(0.25, interpolation="linear")
            q3 = value.quantile(0.75, interpolation="linear")
            low, high = q1 - threshold * (q3 - q1), q3 + threshold * (q3 - q1)
        else:
            mean, std = value.mean(), value.std()
            low, high = mean - threshold * std, mean + threshold * std
        exprs += [
            low.alias(f"{i}:low"),
            high.alias(f"{i}:high"),
            value.count().alias(f"{i}:count"),
            value.min().alias(f"{i}:min"),
            value.max().alias(f"{i}:max"),
        ]
    row = lf.select(exprs).collect().row(0, named=True)
    bounds = []
    for i in range(len(columns)):
        low, high = row[f"{i}:low"], row[f"{i}:high"]
        # W stałej kolumnie błąd zaokrąglenia średniej oznaczyłby wszystkie wartości
        if row[f"{i}:min"] == row[f"{i}:max"]:
            low = high = row[f"{i}:min"]
        bounds.append((low, high, row[f"{i}:count"]))
    return bounds


def find_outliers(
    lf: pl.LazyFrame,
    columns: list[str] | None = None,
    method: str = "iqr",
    threshold: float | None = None,
) -> dict[str, Any]:
    """
    Wartości odstające w kolumnach liczbowych.

    iqr: poza przedziałem [Q1 - k * IQR, Q3 + k * IQR], domyślnie k = 1,5 (reguła Tukeya)
    zscore: dalej niż k odchyleń standardowych od średniej, domyślnie k = 3

    `row_indices` to numery wierszy liczone od 0 w danych po krokach czyszczenia.
    """
    columns = resolve_numeric_columns(lf, columns)
    if not columns:
        raise InvalidRequestError("Wybierz co najmniej jedną kolumnę liczbową.")
    if len(columns) > MAX_COLUMNS:
        raise InvalidRequestError(f"Wybierz najwyżej {MAX_COLUMNS} kolumn (jest {len(columns)}).")
    threshold = DEFAULT_THRESHOLDS[method] if threshold is None else threshold

    usable, skipped = [], []
    for col, (low, high, count) in zip(
        columns, _bounds(lf, columns, method, threshold), strict=True
    ):
        if low is None or high is None:
            skipped.append(col)
        else:
            usable.append((col, low, high, count))
    if not usable:
        raise InvalidRequestError("Wybrane kolumny mają za mało wartości liczbowych.")

    flags = [
        ((finite(col) < low) | (finite(col) > high)).fill_null(False).alias(f"{i}")
        for i, (col, low, high, _) in enumerate(usable)
    ]
    flagged = lf.select(flags).with_row_index("row").collect()
    names = [str(i) for i in range(len(usable))]
    rows_with_outliers = int(flagged.select(pl.any_horizontal(names).sum()).item())

    results = []
    for name, (col, low, high, count) in zip(names, usable, strict=True):
        rows = flagged.filter(pl.col(name))["row"]
        results.append(
            {
                "column": col,
                "lower_bound": low,
                "upper_bound": high,
                "count": count,
                "outliers_count": len(rows),
                "outliers_percent": len(rows) / count * 100,
                "row_indices": rows.head(MAX_ROW_INDICES).to_list(),
            }
        )

    warnings = []
    if skipped:
        warnings.append(f"Pominięte kolumny bez wystarczających danych: {', '.join(skipped)}.")
    zero_iqr = [
        r["column"]
        for r in results
        if r["lower_bound"] == r["upper_bound"] and r["outliers_count"] > 0
    ]
    if zero_iqr:
        warnings.append(
            "Rozstęp ćwiartkowy wynosi 0, więc każda wartość inna niż typowa liczy się jako "
            f"odstająca: {', '.join(zero_iqr)}."
        )

    total_rows = len(flagged)
    worst = max(results, key=lambda r: r["outliers_percent"])
    if rows_with_outliers == 0:
        interpretation = "Nie znaleziono wartości odstających w wybranych kolumnach."
    else:
        interpretation = (
            f"Wartości odstające ma {format_number(rows_with_outliers)} z "
            f"{format_number(total_rows)} wierszy "
            f"({format_number(rows_with_outliers / total_rows * 100, 2)}%). "
            f"Najwięcej jest ich w kolumnie {worst['column']}: "
            f"{format_number(worst['outliers_percent'], 2)}% wartości. "
            "Wartość odstająca nie musi być błędem, więc warto ją sprawdzić przed usunięciem."
        )
    rule = "IQR (rozstęp ćwiartkowy)" if method == "iqr" else "Z-score"
    return {
        "analysis": "outliers",
        "method": method,
        "threshold": threshold,
        "rows_count": total_rows,
        "rows_with_outliers": rows_with_outliers,
        "columns": results,
        "interpretation": interpretation,
        "metrics": [
            {"label": "Metoda", "value": rule},
            metric("Próg", threshold),
            metric("Liczba wierszy", total_rows),
            metric("Wiersze z wartością odstającą", rows_with_outliers),
        ],
        "tables": [
            table(
                "Granice i liczba wartości odstających",
                ["Kolumna", "Dolna granica", "Górna granica", "N", "Odstające", "Odstające (%)"],
                [
                    [
                        r["column"],
                        format_precise(r["lower_bound"]),
                        format_precise(r["upper_bound"]),
                        r["count"],
                        r["outliers_count"],
                        format_number(r["outliers_percent"], 2),
                    ]
                    for r in results
                ],
            )
        ],
        "warnings": warnings,
        "image": outlier_share_bars(
            [r["column"] for r in results], [r["outliers_percent"] for r in results]
        ),
    }
