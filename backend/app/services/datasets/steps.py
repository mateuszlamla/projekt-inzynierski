"""
Kroki czyszczenia potoku danych. Każdy krok to słownik {"type": ..., "params": {...}}
zamieniany na operację na pl.LazyFrame.
"""

import polars as pl

from app.exceptions import InvalidRequestError

TYPE_MAP = {
    "Int64": pl.Int64,
    "Float64": pl.Float64,
    "String": pl.String,
    "Boolean": pl.Boolean,
}


STEP_TYPES = ("drop_nulls", "fill_null", "drop_duplicates", "filter", "cast")
FILTER_OPERATORS = ("eq", "gt", "lt")


def validate_step(lf: pl.LazyFrame, step: dict):
    """
    Sprawdza krok przed zapisaniem: typ, parametry, kolumny i wykonanie na danych.

    Raises:
        InvalidRequestError: kroku nie da się wykonać
    """
    kind, p = step["type"], step["params"]
    if kind not in STEP_TYPES:
        raise InvalidRequestError(
            f"Nieznany typ kroku '{kind}'. Dostępne: {', '.join(STEP_TYPES)}."
        )

    schema = lf.collect_schema()
    required = {"fill_null": ("column", "value"), "filter": ("column", "operator", "value")}
    required["cast"] = ("column", "target_type")
    missing = [name for name in required.get(kind, ()) if name not in p]
    if missing:
        raise InvalidRequestError(f"Brak parametrów kroku: {', '.join(missing)}.")

    columns = [p["column"]] if "column" in p else p.get("columns") or []
    if isinstance(columns, str):
        columns = [columns]
    unknown = [str(name) for name in columns if name not in schema]
    if unknown:
        raise InvalidRequestError(f"Nieznana kolumna: {', '.join(unknown)}.")

    if kind == "filter" and p["operator"] not in FILTER_OPERATORS:
        raise InvalidRequestError(f"Nieznany operator filtra '{p['operator']}'.")
    if kind == "cast" and p["target_type"] not in TYPE_MAP:
        raise InvalidRequestError(f"Nieznany typ docelowy '{p['target_type']}'.")
    if kind in ("filter", "fill_null"):
        column = p["column"]
        if schema[column].is_numeric() and not isinstance(p["value"], int | float):
            raise InvalidRequestError(
                f"Kolumna '{column}' jest liczbowa, a podana wartość nie jest liczbą."
            )

    try:
        result = apply_step(lf, step)
        result.head(50).collect()
        result.select(pl.len()).collect()
    except (pl.exceptions.PolarsError, TypeError, ValueError) as exc:
        raise InvalidRequestError(f"Nie można wykonać kroku: {exc}") from exc


def apply_step(lf: pl.LazyFrame, step: dict) -> pl.LazyFrame:
    t = step["type"]
    p = step["params"]

    if t == "drop_nulls":
        return lf.drop_nulls(subset=p.get("columns"))
    if t == "fill_null":
        return lf.with_columns(pl.col(p["column"]).fill_null(p["value"]))
    if t == "drop_duplicates":
        return lf.unique(subset=p.get("columns"), keep="first")
    if t == "filter":
        return _apply_filter(lf, p)
    if t == "cast" and p["target_type"] in TYPE_MAP:
        return lf.with_columns(pl.col(p["column"]).cast(TYPE_MAP[p["target_type"]], strict=False))
    return lf


def _apply_filter(lf: pl.LazyFrame, p: dict) -> pl.LazyFrame:
    col, op, val = pl.col(p["column"]), p["operator"], p["value"]
    if op == "eq":
        return lf.filter(col == val)
    if op == "gt":
        return lf.filter(col > val)
    if op == "lt":
        return lf.filter(col < val)
    return lf
