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
# Ostateczny model jest uczony na wszystkich wierszach.
SWEEP_SAMPLE = 10_000
SILHOUETTE_SAMPLE = 3_000
PLOT_SAMPLE = 3_000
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

    frame = lf.select([finite(c) for c in columns]).collect()
    raw = frame.to_numpy()
    complete = ~np.isnan(raw).any(axis=1)
    data = raw[complete]
    if len(data) == 0:
        raise InvalidRequestError("Brak wierszy z kompletem wartości w wybranych kolumnach.")

    rng = np.random.default_rng(SEED)
    # Odchylenie stałej kolumny bywa różne od zera przez błąd zaokrąglenia średniej
    is_constant = data.min(axis=0) == data.max(axis=0)
    constant = [c for c, flag in zip(columns, is_constant, strict=True) if flag]
    features = data - data.mean(axis=0)
    if standardize:
        features = features / np.where(is_constant, 1, data.std(axis=0))

    sweep_data = features[_sample(rng, len(features), SWEEP_SAMPLE)]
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

    fitted = model_class(k, n_init=10, random_state=SEED).fit(features).labels_
    order = np.argsort(-np.bincount(fitted, minlength=k), kind="stable")
    labels = np.empty(k, dtype=int)
    labels[order] = np.arange(k)
    labels = labels[fitted]
    clusters = [
        {
            "cluster": i + 1,
            "size": int((labels == i).sum()),
            "center": dict(zip(columns, map(float, data[labels == i].mean(axis=0)), strict=True)),
        }
        for i in range(k)
    ]

    shown = _sample(rng, len(data), PLOT_SAMPLE)
    if len(columns) == 2:
        points, axis_labels = data[shown], (columns[0], columns[1])
    else:
        # Więcej wymiarów pokazujemy na dwóch głównych składowych (PCA)
        axes = np.linalg.eigh(np.cov(features, rowvar=False))[1][:, ::-1][:, :2]
        points, axis_labels = features[shown] @ axes, ("Składowa główna 1", "Składowa główna 2")

    skipped_rows = int(len(raw) - len(data))
    warnings = []
    if skipped_rows:
        warnings.append(f"Pominięte wiersze z brakami danych: {format_number(skipped_rows)}.")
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
        "samples_count": len(data),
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
            metric("Liczba obserwacji", len(data)),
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
        "image": cluster_plots(points, labels[shown], axis_labels, sweep, k),
    }
