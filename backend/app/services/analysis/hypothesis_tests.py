"""Testy statystyczne: t-Studenta (próby niezależne i sparowane) oraz chi-kwadrat niezależności."""

from typing import Any

import numpy as np
import polars as pl

from app.exceptions import InvalidRequestError
from app.schemas.analysis import IndependentTTestRequest, PairedTTestRequest
from app.services.analysis.common import (
    ALPHA,
    finite,
    format_interval,
    format_p,
    load_library,
    metric,
    number_or_none,
    p_text,
    require_columns,
    resolve_numeric_columns,
    table,
)
from app.services.analysis.plots import box_plot, share_bars
from app.services.formatting import format_number

MIN_GROUP_SIZE = 2
# Od tej liczebności rozkład średniej jest zwykle bliski normalnemu (centralne twierdzenie
# graniczne), więc odchylenie danych od normalności nie podważa testu t
NORMALITY_MATTERS_BELOW = 30
MAX_GROUP_VALUES = 100
# Rozmiar tabeli krzyżowej, która mieści się na stronie raportu
MAX_TABLE_ROWS = 30
MAX_TABLE_COLUMNS = 8


def group_values(lf: pl.LazyFrame, column: str) -> dict[str, Any]:
    """Wartości kolumny grupującej od najliczniejszych, do wyboru grup w teście t."""
    require_columns(lf.collect_schema(), [column])
    counts = (
        lf.select(pl.col(column).cast(pl.String).alias("value"))
        .drop_nulls()
        .group_by("value")
        .agg(pl.len().alias("count"))
        .sort(["count", "value"], descending=[True, False])
        .head(MAX_GROUP_VALUES + 1)
        .collect()
        .to_dicts()
    )
    return {"values": counts[:MAX_GROUP_VALUES], "truncated": len(counts) > MAX_GROUP_VALUES}


def _effect_size(d: float) -> str:
    """Wielkość efektu d Cohena według progów 0,2 / 0,5 / 0,8."""
    d = abs(d)
    if d < 0.2:
        return "znikomy"
    if d < 0.5:
        return "mały"
    if d < 0.8:
        return "średni"
    return "duży"


def _normality_warnings(stats, samples: dict[str, np.ndarray]) -> list[str]:
    warnings = []
    for name, values in samples.items():
        if len(values) >= NORMALITY_MATTERS_BELOW:
            continue
        # Test Shapiro-Wilka wymaga co najmniej trzech różnych wartości
        if len(values) < 3 or np.ptp(values) == 0:
            warnings.append(f"{name}: za mało danych, żeby sprawdzić normalność rozkładu.")
            continue
        p = float(stats.shapiro(values).pvalue)
        if p < ALPHA:
            warnings.append(
                f"{name}: mała próba (N = {len(values)}) o rozkładzie odbiegającym od normalnego "
                f"(test Shapiro-Wilka, {p_text(p)}). Wynik testu t może być niedokładny."
            )
    return warnings


def _t_result(
    variant: str,
    names: tuple[str, str],
    samples: tuple[np.ndarray, np.ndarray],
    result,
    cohens_d: float,
    value_label: str,
    subject: str,
    warnings: list[str],
) -> dict[str, Any]:
    a, b = samples
    difference = float(a.mean() - b.mean())
    interval = result.confidence_interval(confidence_level=1 - ALPHA)
    ci = [number_or_none(interval.low), number_or_none(interval.high)]
    t, p, df = float(result.statistic), float(result.pvalue), float(result.df)

    means = f"{format_number(float(a.mean()))} i {format_number(float(b.mean()))}"
    if p < ALPHA:
        interpretation = (
            f"Średnie {subject} ({means}) różnią się istotnie statystycznie "
            f"({p_text(p)}, poziom istotności 0,05). "
            f"Efekt jest {_effect_size(cohens_d)} (|d Cohena| = {format_number(abs(cohens_d))})."
        )
    else:
        interpretation = (
            f"Nie wykazano istotnej różnicy średnich {subject} ({means}; "
            f"{p_text(p)}, poziom istotności 0,05). Nie dowodzi to, że średnie są równe."
        )

    label = "t Welcha, próby niezależne" if variant == "independent" else "t, próby sparowane"
    return {
        "analysis": "t_test",
        "variant": variant,
        "groups": [
            {
                "name": name,
                "count": len(values),
                "mean": float(values.mean()),
                "std": float(values.std(ddof=1)),
            }
            for name, values in zip(names, samples, strict=True)
        ],
        "t_statistic": t,
        "degrees_of_freedom": df,
        "p_value": p,
        "mean_difference": difference,
        "difference_ci": ci,
        "cohens_d": cohens_d,
        "interpretation": interpretation,
        "metrics": [
            {"label": "Test", "value": label},
            metric("Statystyka t", t),
            metric("Stopnie swobody", round(df, 1)),
            {"label": "Wartość p", "value": format_p(p)},
            metric("Różnica średnich", difference),
            {"label": "95% przedział ufności różnicy", "value": format_interval(*ci)},
            metric("d Cohena", cohens_d),
        ],
        "tables": [
            table(
                f"Porównywane grupy: {value_label}",
                ["Grupa", "N", "Średnia", "Odch. std."],
                [
                    [name, len(values), float(values.mean()), float(values.std(ddof=1))]
                    for name, values in zip(names, samples, strict=True)
                ],
            )
        ],
        "warnings": warnings,
        "image": box_plot(list(samples), list(names), value_label),
    }


def t_test_independent(
    lf: pl.LazyFrame,
    value_col: str,
    group_col: str,
    group_a: str | None = None,
    group_b: str | None = None,
) -> dict[str, Any]:
    """
    Porównanie średnich `value_col` w dwóch grupach. Test w wersji Welcha nie zakłada równych
    wariancji. Grupy można pominąć, gdy kolumna grupująca ma dokładnie dwie wartości.
    """
    require_columns(lf.collect_schema(), [value_col, group_col])
    if value_col == group_col:
        raise InvalidRequestError("Kolumna wartości i kolumna grupująca muszą być różne.")
    resolve_numeric_columns(lf, [value_col])

    if group_a is None or group_b is None:
        found = [v["value"] for v in group_values(lf, group_col)["values"]]
        if len(found) != 2:
            raise InvalidRequestError(
                f"Kolumna {group_col} nie ma dokładnie dwóch wartości. Wybierz grupy do porównania."
            )
        group_a, group_b = sorted(found)
    if group_a == group_b:
        raise InvalidRequestError("Wybierz dwie różne grupy.")

    data = (
        lf.select(finite(value_col).alias("value"), pl.col(group_col).cast(pl.String).alias("g"))
        .filter(pl.col("g").is_in([group_a, group_b]))
        .drop_nulls()
        .collect()
    )
    a, b = (data.filter(pl.col("g") == g)["value"].to_numpy() for g in (group_a, group_b))
    for name, values in ((group_a, a), (group_b, b)):
        if len(values) < MIN_GROUP_SIZE:
            raise InvalidRequestError(f"Grupa {name} ma za mało wartości (N = {len(values)}).")
    if np.ptp(a) == 0 and np.ptp(b) == 0:
        raise InvalidRequestError("Wartości w obu grupach są stałe, test t nie jest możliwy.")

    stats = load_library("scipy.stats")
    result = stats.ttest_ind(a, b, equal_var=False)
    pooled = np.sqrt(
        ((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1)) / (len(a) + len(b) - 2)
    )
    return _t_result(
        "independent",
        (group_a, group_b),
        (a, b),
        result,
        float((a.mean() - b.mean()) / pooled),
        value_col,
        f"{value_col} w grupach {group_a} i {group_b}",
        _normality_warnings(stats, {f"Grupa {group_a}": a, f"Grupa {group_b}": b}),
    )


def t_test_paired(lf: pl.LazyFrame, col_a: str, col_b: str) -> dict[str, Any]:
    """Porównanie dwóch pomiarów tych samych obiektów, np. przed i po (jeden wiersz = para)."""
    if col_a == col_b:
        raise InvalidRequestError("Wybierz dwie różne kolumny.")
    resolve_numeric_columns(lf, [col_a, col_b])
    data = lf.select([finite(col_a), finite(col_b)]).drop_nulls().collect()
    if len(data) < MIN_GROUP_SIZE:
        raise InvalidRequestError(f"Za mało kompletnych par (N = {len(data)}).")

    a, b = data[col_a].to_numpy(), data[col_b].to_numpy()
    differences = a - b
    if np.ptp(differences) == 0:
        raise InvalidRequestError("Różnica jest taka sama w każdej parze, test t nie jest możliwy.")

    stats = load_library("scipy.stats")
    return _t_result(
        "paired",
        (col_a, col_b),
        (a, b),
        stats.ttest_rel(a, b),
        float(differences.mean() / differences.std(ddof=1)),
        f"{col_a}, {col_b}",
        f"kolumn {col_a} i {col_b}",
        _normality_warnings(stats, {"Różnice w parach": differences}),
    )


def t_test(lf: pl.LazyFrame, req: IndependentTTestRequest | PairedTTestRequest) -> dict[str, Any]:
    """Wariant testu t wybrany w żądaniu, wspólny dla endpointu i raportu."""
    if req.variant == "paired":
        return t_test_paired(lf, req.col_a, req.col_b)
    return t_test_independent(lf, req.value_col, req.group_col, req.group_a, req.group_b)


def _association(v: float) -> str:
    """Siła związku V Craméra, te same progi co dla korelacji."""
    if v < 0.1:
        return "znikomy"
    if v < 0.3:
        return "słaby"
    if v < 0.5:
        return "umiarkowany"
    return "silny"


def chi_square(lf: pl.LazyFrame, col_a: str, col_b: str) -> dict[str, Any]:
    """
    Test niezależności dwóch zmiennych kategorycznych. Dla tabeli 2 × 2 statystyka ma poprawkę
    Yatesa. V Craméra liczone jest ze statystyki bez poprawki.
    """
    if col_a == col_b:
        raise InvalidRequestError("Wybierz dwie różne kolumny.")
    require_columns(lf.collect_schema(), [col_a, col_b])
    counts = (
        lf.select(
            pl.col(col_a).cast(pl.String).alias("a"), pl.col(col_b).cast(pl.String).alias("b")
        )
        .drop_nulls()
        .group_by(["a", "b"])
        .agg(pl.len().alias("n"))
        .collect()
    )
    a_labels, b_labels = (counts[c].unique().sort().to_list() for c in ("a", "b"))
    # Zmienna z mniejszą liczbą kategorii trafia do kolumn, żeby tabela mieściła się na stronie
    if len(b_labels) > len(a_labels):
        counts = counts.rename({"a": "b", "b": "a"})
        a_labels, b_labels, col_a, col_b = b_labels, a_labels, col_b, col_a
    if len(b_labels) < 2:
        raise InvalidRequestError("Każda z kolumn musi mieć co najmniej dwie różne wartości.")
    if len(a_labels) > MAX_TABLE_ROWS or len(b_labels) > MAX_TABLE_COLUMNS:
        raise InvalidRequestError(
            f"Za dużo kategorii ({len(a_labels)} × {len(b_labels)}). Test obsługuje tabele do "
            f"{MAX_TABLE_ROWS} × {MAX_TABLE_COLUMNS}; wybierz kolumny kategoryczne."
        )

    observed = np.zeros((len(a_labels), len(b_labels)), dtype=int)
    row_of = {label: i for i, label in enumerate(a_labels)}
    col_of = {label: j for j, label in enumerate(b_labels)}
    for row in counts.iter_rows(named=True):
        observed[row_of[row["a"]], col_of[row["b"]]] = row["n"]

    stats = load_library("scipy.stats")
    result = stats.chi2_contingency(observed)
    chi2, p, dof = float(result.statistic), float(result.pvalue), int(result.dof)
    total = int(observed.sum())
    uncorrected = float(stats.chi2_contingency(observed, correction=False).statistic)
    cramers_v = float(np.sqrt(uncorrected / (total * (min(observed.shape) - 1))))

    warnings = []
    expected = result.expected_freq
    low_share = float((expected < 5).mean())
    # Warunek Cochrana: najwyżej 20% liczebności oczekiwanych poniżej 5 i żadna poniżej 1
    if low_share > 0.2 or expected.min() < 1:
        warnings.append(
            f"Liczebności oczekiwane poniżej 5 ma {format_number(low_share * 100, 1)}% komórek "
            f"(najmniejsza: {format_number(float(expected.min()), 2)}). Wynik testu może być "
            "niedokładny; warto połączyć rzadkie kategorie."
        )

    if p < ALPHA:
        interpretation = (
            f"Zmienne {col_a} i {col_b} są zależne ({p_text(p)}, poziom istotności 0,05). "
            f"Związek jest {_association(cramers_v)} (V Craméra = {format_number(cramers_v)})."
        )
    else:
        interpretation = (
            f"Nie wykazano istotnego związku między {col_a} i {col_b} "
            f"({p_text(p)}, poziom istotności 0,05)."
        )
    return {
        "analysis": "chi_square",
        "row_column": col_a,
        "column_column": col_b,
        "row_labels": a_labels,
        "column_labels": b_labels,
        "observed": observed.tolist(),
        "expected": expected.tolist(),
        "chi2": chi2,
        "degrees_of_freedom": dof,
        "p_value": p,
        "cramers_v": cramers_v,
        "samples_count": total,
        "interpretation": interpretation,
        "metrics": [
            metric("Statystyka χ²", chi2),
            metric("Stopnie swobody", dof),
            {"label": "Wartość p", "value": format_p(p)},
            metric("V Craméra", cramers_v),
            metric("Liczba obserwacji", total),
        ],
        "tables": [
            table(
                f"Liczebności: {col_a} (wiersze) i {col_b} (kolumny)",
                [col_a, *b_labels, "Razem"],
                [
                    [label, *map(int, row), int(row.sum())]
                    for label, row in zip(a_labels, observed, strict=True)
                ],
            )
        ],
        "warnings": warnings,
        "image": share_bars(observed, a_labels, b_labels, col_a, col_b),
    }
