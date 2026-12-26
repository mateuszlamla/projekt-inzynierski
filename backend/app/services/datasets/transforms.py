"""
Zbiory pochodne: każdy węzeł transformacji zapisuje wynik jako osobny Parquet
z własnym file_id. Zbiór pamięta przepis (operacja i źródła), więc można go
przeliczyć po zmianie źródła i wygenerować z niego kod.
"""

import polars as pl

from app.exceptions import InvalidRequestError
from app.services.datasets.steps import (
    apply_join,
    apply_step,
    join_suffix,
    step_to_code,
    validate_step,
)

OPERATION_LABELS = {
    "filter": "filtr",
    "drop_duplicates": "bez duplikatów",
    "drop_nulls": "bez braków",
    "fill_null": "uzupełnione braki",
    "cast": "zmiana typu",
    "join": "połączenie",
}


def build(operation: dict, sources: list[pl.LazyFrame]) -> tuple[pl.LazyFrame, dict]:
    """Zwraca leniwy wynik operacji i operację ze znormalizowanymi parametrami."""
    expected = 2 if operation["type"] == "join" else 1
    if len(sources) != expected:
        raise InvalidRequestError(f"Ta operacja wymaga liczby wejść: {expected}.")
    if operation["type"] == "join":
        result = apply_join(sources[0], sources[1], operation["params"])
        suffix = join_suffix(sources[0], sources[1], operation["params"])
        return result, {**operation, "params": {**operation["params"], "suffix": suffix}}
    step = validate_step(sources[0], operation)
    return apply_step(sources[0], step), step


def cast_warnings(operation: dict, source: pl.LazyFrame, result: pl.LazyFrame) -> list[str]:
    """Ile wartości zmiana typu zamieniła na puste."""
    if operation["type"] != "cast":
        return []
    count = pl.col(operation["params"]["column"]).null_count()
    lost = result.select(count).collect().item() - source.select(count).collect().item()
    if not lost:
        return []
    return [f"Wartości, których nie dało się zamienić i są teraz puste: {lost}."]


def join_code(params: dict) -> str:
    how = {"outer": "full"}.get(params.get("how", "inner"), params.get("how", "inner"))
    return (
        f"lf = lf.join(right, left_on={params['left_on']!r}, right_on={params['right_on']!r}, "
        f"how={how!r}, coalesce=True, maintain_order='left', "
        f"suffix={params.get('suffix', '_right')!r})"
    )


def operation_code(operation: dict) -> str:
    if operation["type"] == "join":
        return join_code(operation["params"])
    return step_to_code(operation)
