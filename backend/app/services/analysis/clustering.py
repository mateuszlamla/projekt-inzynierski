from collections.abc import Iterator
from typing import Any

import numpy as np
import polars as pl

from app.exceptions import InvalidRequestError
from app.services.analysis.common import (
    finite,
    format_precise,
    load_library,
    metric,
    resolve_numeric_columns,
    table,
)
from app.services.analysis.plots import cluster_plots
from app.services.formatting import format_number

MIN_K, MAX_K = 2, 10
SWEEP_MAX_K = 8
MAX_COLUMNS = 15
# Dobór k porównuje kilka modeli, a silhouette ma koszt kwadratowy, więc działają na próbkach.
# Ostateczny model jest uczony najwyżej na FIT_SAMPLE wierszach (sklearn kopiuje dane przy
# uczeniu, więc na dziesiątkach milionów wierszy kończy się pamięć), a potem po kawałku
# przypisuje do klastrów wszystkie wiersze. Z nich pochodzą liczebności i centra.
SWEEP_SAMPLE = 10_000
SILHOUETTE_SAMPLE = 3_000
PLOT_SAMPLE = 3_000
FIT_SAMPLE = 200_000
BATCH_ROWS = 500_000
SEED = 42


def _structure(silhouette: float) -> str:
    """Ocena podziału według progów Kaufmana i Rousseeuwa (0,25 / 0,5 / 0,7)."""
    if silhouette <= 0.25:
        return "dane nie tworzą wyraźnych klastrów"
    if silhouette <= 0.5:
        return "struktura klastrów jest słaba"
    if silhouette <= 0.7:
        return "struktura klastrów jest wyraźna"
    return "struktura klastrów jest silna"


def _sample(rng: np.random.Generator, size: int, limit: int) -> np.ndarray:
    return np.arange(size) if size <= limit else np.sort(rng.choice(size, limit, replace=False))


def _batches(data: pl.LazyFrame) -> Iterator[np.ndarray]:
    for batch in data.collect_batches(chunk_size=BATCH_ROWS):
        for part in batch.iter_slices(BATCH_ROWS):
            yield part.to_numpy()


def _rows(data: pl.LazyFrame, indices: np.ndarray) -> np.ndarray:
    """Wiersze o podanych, posortowanych numerach, bez wczytywania całych danych."""
    picked, offset = [], 0
    for batch in _batches(data):
        start, stop = np.searchsorted(indices, [offset, offset + len(batch)])
        picked.append(batch[indices[start:stop] - offset])
        offset += len(batch)
    return np.concatenate(picked)


def kmeans(
    lf: pl.LazyFrame,
    columns: list[str] | None = None,
    k: int | None = None,
    standardize: bool = True,
) -> dict[str, Any]:
    """
    Klasteryzacja k-średnich. Bez podanego `k` wybiera wartość o najwyższym silhouette.
    Klastry są numerowane od najliczniejszego, a centra podane w jednostkach danych.
    Wiersze z brakami w wybranych kolumnach są pomijane.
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

    def per_column(name: str) -> np.ndarray:
        return np.array([stats[f"{name}{i}"].item() for i in range(len(columns))])

    # Odchylenie stałej kolumny bywa różne od zera przez błąd zaokrąglenia średniej
    is_constant = per_column("min") == per_column("max")
    constant = [c for c, flag in zip(columns, is_constant, strict=True) if flag]
    mean = per_column("mean")
    scale = np.where(is_constant, 1, per_column("std")) if standardize else 1

    def standardized(values: np.ndarray) -> np.ndarray:
        return (values - mean) / scale

    rng = np.random.default_rng(SEED)
    sweep_rows = _sample(rng, n, SWEEP_SAMPLE)
    plot_rows = _sample(rng, n, PLOT_SAMPLE)
    fit_rows = _sample(rng, n, FIT_SAMPLE)
    # Wszystkie próbki zbierane są w jednym przejściu przez dane
    needed = np.union1d(np.union1d(sweep_rows, plot_rows), fit_rows)
    sample = _rows(data, needed)

    def pick(rows: np.ndarray) -> np.ndarray:
        return sample[np.searchsorted(needed, rows)]

    sweep_data = standardized(pick(sweep_rows))
    distinct = len(np.unique(sweep_data, axis=0))
    # Silhouette wymaga k < liczby punktów, a k-średnich najwyżej tylu klastrów, ile jest punktów
    max_k = min(SWEEP_MAX_K, distinct - 1)
    if max_k < MIN_K:
        raise InvalidRequestError("Za mało różnych wierszy, żeby wyznaczyć klastry.")
    if k is not None and k > distinct - 1:
        raise InvalidRequestError(f"Liczba klastrów może wynosić najwyżej {distinct - 1}.")

    model_class = load_library("sklearn.cluster").KMeans
    silhouette_score = load_library("sklearn.metrics").silhouette_score

    sweep = []
    for candidate in range(MIN_K, max(max_k, k or 0) + 1):
        model = model_class(candidate, n_init=10, random_state=SEED).fit(sweep_data)
        # Losowanie wewnątrz silhouette_score mogłoby trafić tylko na jeden klaster
        chosen = _sample(np.random.default_rng(SEED), len(sweep_data), SILHOUETTE_SAMPLE)
        found = len(np.unique(model.labels_[chosen]))
        score = (
            float(silhouette_score(sweep_data[chosen], model.labels_[chosen]))
            if 1 < found < len(chosen)
            else 0.0
        )
        sweep.append({"k": candidate, "inertia": float(model.inertia_), "silhouette": score})

    auto = k is None
    if auto:
        k = max(sweep, key=lambda row: row["silhouette"])["k"]
    silhouette = next(row["silhouette"] for row in sweep if row["k"] == k)

    model = model_class(k, n_init=10, random_state=SEED).fit(standardized(pick(fit_rows)))
    sizes = np.zeros(k, dtype=np.int64)
    sums = np.zeros((k, len(columns)))
    products = np.zeros((len(columns), len(columns)))
    for batch in _batches(data):
        features = standardized(batch)
        found = model.predict(features)
        sizes += np.bincount(found, minlength=k)
        # Sumy odchyleń od średniej są dokładne także dla dużych liczb, np. znaczników czasu
        for col in range(len(columns)):
            sums[:, col] += np.bincount(found, weights=batch[:, col] - mean[col], minlength=k)
        products += features.T @ features

    order = np.argsort(-sizes, kind="stable")
    number = np.empty(k, dtype=int)
    number[order] = np.arange(k)
    centers = mean + sums / sizes[:, None]
    clusters = [
        {
            "cluster": i + 1,
            "size": int(sizes[found]),
            "center": dict(zip(columns, map(float, centers[found]), strict=True)),
        }
        for i, found in enumerate(order)
    ]

    shown = pick(plot_rows)
    shown_labels = number[model.predict(standardized(shown))]
    if len(columns) == 2:
        points, axis_labels = shown, (columns[0], columns[1])
    else:
        # Więcej wymiarów pokazujemy na dwóch głównych składowych (PCA).
        # Cechy mają średnią zero, więc suma iloczynów daje macierz kowariancji.
        axes = np.linalg.eigh(products / (n - 1))[1][:, ::-1][:, :2]
        points = standardized(shown) @ axes
        axis_labels = ("Składowa główna 1", "Składowa główna 2")

    skipped_rows = int(lf.select(pl.len()).collect(engine="streaming").item() - n)
    warnings = []
    if skipped_rows:
        warnings.append(f"Pominięte wiersze z brakami danych: {format_number(skipped_rows)}.")
    if n > FIT_SAMPLE:
        warnings.append(
            f"Model wyznaczono na losowej próbie {format_number(FIT_SAMPLE)} wierszy, "
            "a do klastrów przypisano wszystkie."
        )
    if constant:
        warnings.append(
            f"Kolumny o stałej wartości nie wpływają na podział: {', '.join(constant)}."
        )
    if not standardize:
        warnings.append(
            "Bez standaryzacji o podziale decydują głównie kolumny o największych wartościach."
        )

    smallest, largest = clusters[-1]["size"], clusters[0]["size"]
    how = "Najlepszy podział według silhouette" if auto else "Wybrany podział"
    return {
        "analysis": "kmeans",
        "columns": columns,
        "k": k,
        "auto_k": auto,
        "standardize": standardize,
        "silhouette": silhouette,
        "clusters": clusters,
        "sweep": sweep,
        "samples_count": n,
        "skipped_rows": skipped_rows,
        "interpretation": (
            f"{how} ma {k} {'klastry' if k < 5 else 'klastrów'} "
            f"o liczebności od {format_number(smallest)} do {format_number(largest)}. "
            f"Silhouette = {format_number(silhouette)}: {_structure(silhouette)}."
        ),
        "metrics": [
            metric("Liczba klastrów k", k),
            {"label": "Dobór k", "value": "automatyczny" if auto else "ręczny"},
            metric("Silhouette", silhouette),
            metric("Liczba obserwacji", n),
            {"label": "Standaryzacja", "value": "tak" if standardize else "nie"},
        ],
        "tables": [
            table(
                "Centra klastrów (średnie)",
                ["Kolumna", *(f"Klaster {c['cluster']}" for c in clusters)],
                [
                    ["Liczba wierszy", *(c["size"] for c in clusters)],
                    *(
                        [col, *(format_precise(c["center"][col]) for c in clusters)]
                        for col in columns
                    ),
                ],
            ),
            table(
                "Dobór liczby klastrów",
                ["k", "Suma kwadratów odległości", "Silhouette"],
                [[str(row["k"]), row["inertia"], row["silhouette"]] for row in sweep],
            ),
        ],
        "warnings": warnings,
        "image": cluster_plots(points, shown_labels, axis_labels, sweep, k),
    }
