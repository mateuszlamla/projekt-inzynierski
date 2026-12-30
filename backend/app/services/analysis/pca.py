from typing import Any

import numpy as np
import polars as pl

from app.exceptions import InvalidRequestError
from app.services.analysis.common import (
    batches,
    finite,
    metric,
    resolve_numeric_columns,
    sample_indices,
    table,
    take_rows,
)
from app.services.analysis.plots import pca_plots
from app.services.formatting import format_number

MAX_COLUMNS = 30
# Tyle składowych można pokazać w tabeli ładunków
MAX_COMPONENTS = 10
# Automatyczny dobór: najmniej składowych, które łącznie wyjaśniają tyle zmienności
VARIANCE_TARGET = 0.8
PLOT_SAMPLE = 3_000
BATCH_ROWS = 500_000
SEED = 42


def _percent(share: float) -> str:
    return f"{format_number(float(share) * 100, 1)}%"


def pca(
    lf: pl.LazyFrame,
    columns: list[str] | None = None,
    components: int | None = None,
    standardize: bool = True,
) -> dict[str, Any]:
    """
    Analiza głównych składowych. Liczona na wszystkich wierszach z macierzy kowariancji
    (po standaryzacji: korelacji) sumowanej po kawałku, więc nie wczytuje całego zbioru.
    Ładunki to korelacje kolumn ze składowymi. Wiersze z brakami w wybranych kolumnach
    i kolumny o stałej wartości są pomijane.
    """
    columns = resolve_numeric_columns(lf, columns)
    if len(columns) < 2:
        raise InvalidRequestError("Wybierz co najmniej dwie kolumny liczbowe.")
    if len(columns) > MAX_COLUMNS:
        raise InvalidRequestError(f"Wybierz najwyżej {MAX_COLUMNS} kolumn (jest {len(columns)}).")

    data = lf.select([finite(c) for c in columns]).drop_nulls()
    stats = data.select(
        pl.len().alias("n"),
        *(pl.col(c).mean().alias(f"mean{i}") for i, c in enumerate(columns)),
        *(pl.col(c).std(ddof=0).alias(f"std{i}") for i, c in enumerate(columns)),
        *(pl.col(c).min().alias(f"min{i}") for i, c in enumerate(columns)),
        *(pl.col(c).max().alias(f"max{i}") for i, c in enumerate(columns)),
    ).collect(engine="streaming")
    n = stats["n"].item()
    if n == 0:
        raise InvalidRequestError("Brak wierszy z kompletem wartości w wybranych kolumnach.")

    # Stałość sprawdzana przez min i max: odchylenie bywa różne od zera przez błąd zaokrąglenia
    used = [i for i in range(len(columns)) if stats[f"min{i}"].item() != stats[f"max{i}"].item()]
    constant = [c for i, c in enumerate(columns) if i not in used]
    if len(used) < 2:
        raise InvalidRequestError("Potrzebne są co najmniej dwie kolumny o zmiennych wartościach.")
    names = [columns[i] for i in used]
    data = data.select(names)
    mean = np.array([stats[f"mean{i}"].item() for i in used])
    std = np.array([stats[f"std{i}"].item() for i in used])
    scale = std if standardize else np.ones(len(used))

    covariance = np.zeros((len(used), len(used)))
    for batch in batches(data, BATCH_ROWS):
        features = (batch - mean) / scale
        covariance += features.T @ features
    covariance /= n

    values, vectors = np.linalg.eigh(covariance)
    values = np.clip(values[::-1], 0, None)
    vectors = vectors[:, ::-1]
    # Znak wektora własnego jest dowolny: największa co do modułu waga ma być dodatnia
    largest = np.abs(vectors).argmax(axis=0)
    vectors = vectors * np.where(vectors[largest, np.arange(len(used))] < 0, -1, 1)

    shares = values / values.sum()
    cumulative = np.minimum(np.cumsum(shares), 1)
    needed = int(np.searchsorted(cumulative, VARIANCE_TARGET - 1e-9) + 1)
    auto = components is None
    if auto:
        components = min(max(needed, 2), MAX_COMPONENTS)
    elif components > len(used):
        raise InvalidRequestError(f"Liczba składowych może wynosić najwyżej {len(used)}.")

    feature_std = std / scale
    loadings = np.clip(vectors * np.sqrt(values) / feature_std[:, None], -1, 1)

    rows = sample_indices(np.random.default_rng(SEED), n, PLOT_SAMPLE)
    scores = (take_rows(data, rows, BATCH_ROWS) - mean) / scale @ vectors[:, :2]

    skipped_rows = int(lf.select(pl.len()).collect(engine="streaming").item() - n)
    warnings = []
    if skipped_rows:
        warnings.append(f"Pominięte wiersze z brakami danych: {format_number(skipped_rows)}.")
    if constant:
        warnings.append(f"Pominięte kolumny o stałej wartości: {', '.join(constant)}.")
    if not standardize:
        warnings.append(
            "Bez standaryzacji o składowych decydują głównie kolumny o największej wariancji."
        )
    if auto and needed > MAX_COMPONENTS:
        warnings.append(
            f"Do {_percent(VARIANCE_TARGET)} zmienności potrzeba {needed} składowych, "
            f"pokazano {MAX_COMPONENTS}."
        )

    strongest = [names[i] for i in np.argsort(-np.abs(loadings[:, 0]), kind="stable")[:2]]
    numbers = range(1, components + 1)
    return {
        "analysis": "pca",
        "columns": names,
        "components": components,
        "auto_components": auto,
        "standardize": standardize,
        "explained_variance": values.tolist(),
        "explained_ratio": shares.tolist(),
        "loadings": {name: loadings[i, :components].tolist() for i, name in enumerate(names)},
        "samples_count": n,
        "skipped_rows": skipped_rows,
        "interpretation": (
            f"Dwie pierwsze składowe wyjaśniają {_percent(cumulative[1])} zmienności. "
            f"Do zachowania co najmniej {_percent(VARIANCE_TARGET)} potrzeba składowych: "
            f"{needed} z {len(used)}. "
            f"Składowa 1 jest najsilniej związana z kolumnami {strongest[0]} i {strongest[1]}."
        ),
        "metrics": [
            metric("Liczba składowych", components),
            {"label": "Dobór liczby", "value": "automatyczny" if auto else "ręczny"},
            {"label": "Wyjaśniona zmienność", "value": _percent(cumulative[components - 1])},
            metric("Liczba obserwacji", n),
            {"label": "Standaryzacja", "value": "tak" if standardize else "nie"},
        ],
        "tables": [
            table(
                "Wyjaśniona zmienność",
                ["Składowa", "Wartość własna", "Udział", "Udział skumulowany"],
                [
                    [str(i + 1), float(values[i]), _percent(shares[i]), _percent(cumulative[i])]
                    for i in range(len(used))
                ],
            ),
            table(
                "Ładunki (korelacje kolumn ze składowymi)",
                ["Kolumna", *(f"Składowa {i}" for i in numbers)],
                [[name, *map(float, loadings[i, :components])] for i, name in enumerate(names)],
            ),
        ],
        "warnings": warnings,
        "image": pca_plots(scores, loadings[:, :2], names, shares),
    }
