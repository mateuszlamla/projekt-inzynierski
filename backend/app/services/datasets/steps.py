"""
Kroki czyszczenia i transformacji. Każdy krok to słownik {"type": ..., "params": {...}}
zamieniany na operację na pl.LazyFrame oraz na linię kodu Polars.
"""

import math
import re

import polars as pl

from app.exceptions import InvalidRequestError
from app.services.charts.aggregation import apply_filters

TYPE_MAP = {
    "Int64": pl.Int64,
    "Float64": pl.Float64,
    "String": pl.String,
    "Boolean": pl.Boolean,
}

STEP_TYPES = ("drop_nulls", "fill_null", "drop_duplicates", "filter", "cast")
FILTER_OPERATORS = (
    "eq",
    "neq",
    "gt",
    "gte",
    "lt",
    "lte",
    "contains",
    "in",
    "not_in",
    "is_null",
    "not_null",
)
FILL_STRATEGIES = ("constant", "mean", "median", "mode")
JOIN_TYPES = {"inner": "inner", "left": "left", "outer": "full"}
BOOLEAN_WORDS = {
    "true": True,
    "tak": True,
    "1": True,
    "false": False,
    "nie": False,
    "0": False,
}


def normalize_step(schema: pl.Schema, step: dict) -> dict:
    """
    Sprawdza typ, parametry i kolumny kroku. Zwraca krok z wartościami
    zamienionymi na typ kolumny (formularz wysyła teksty, np. "12,5").

    Raises:
        InvalidRequestError: krok jest nieprawidłowy
    """
    kind, p = step["type"], dict(step["params"])
    if kind not in STEP_TYPES:
        raise InvalidRequestError(
            f"Nieznany typ kroku '{kind}'. Dostępne: {', '.join(STEP_TYPES)}."
        )

    required = {"filter": ("column", "operator"), "cast": ("column", "target_type")}
    missing = [name for name in required.get(kind, ()) if not p.get(name)]
    if missing:
        raise InvalidRequestError(f"Brak parametrów kroku: {', '.join(missing)}.")

    columns = _columns_of(p)
    unknown = [str(name) for name in columns if name not in schema]
    if unknown:
        raise InvalidRequestError(f"Nieznana kolumna: {', '.join(unknown)}.")

    if kind == "filter":
        _normalize_filter(schema, p)
    elif kind == "fill_null":
        _normalize_fill(schema, p, columns)
    elif kind == "cast":
        if p["target_type"] not in TYPE_MAP:
            raise InvalidRequestError(f"Nieznany typ docelowy '{p['target_type']}'.")
        _reject_nested(p["column"], schema[p["column"]])
        # Typ źródłowy decyduje o sposobie konwersji, także w generowanym kodzie
        p["source_type"] = str(schema[p["column"]])

    return {**step, "params": p}


def _columns_of(p: dict) -> list:
    if p.get("column"):
        return [p["column"]]
    columns = p.get("columns") or []
    return [columns] if isinstance(columns, str) else list(columns)


def _to_column_value(column: str, dtype: pl.DataType, value):
    if value is None or value == "":
        raise InvalidRequestError(f"Podaj wartość dla kolumny '{column}'.")
    if dtype.is_numeric() and isinstance(value, str):
        text = value.strip().replace(",", ".")
        try:
            return int(text) if text.lstrip("-").isdigit() else float(text)
        except ValueError:
            pass
    if dtype.is_numeric() and not isinstance(value, int | float):
        raise InvalidRequestError(
            f"Kolumna '{column}' jest liczbowa, a podana wartość nie jest liczbą."
        )
    if dtype == pl.Boolean and isinstance(value, str):
        if value.strip().lower() not in BOOLEAN_WORDS:
            raise InvalidRequestError(f"Kolumna '{column}' przyjmuje wartości tak lub nie.")
        return BOOLEAN_WORDS[value.strip().lower()]
    return value


def _reject_nested(column: str, dtype: pl.DataType):
    if dtype.is_nested():
        raise InvalidRequestError(
            f"Kolumna '{column}' zawiera listy lub obiekty z JSON. "
            "Można tylko sprawdzić, czy jest pusta."
        )


def _normalize_filter(schema: pl.Schema, p: dict):
    column, operator = p["column"], p["operator"]
    if operator not in FILTER_OPERATORS:
        raise InvalidRequestError(f"Nieznany operator filtra '{operator}'.")
    if operator in ("is_null", "not_null"):
        p["value"] = None
        return
    dtype = schema[column]
    _reject_nested(column, dtype)
    if operator == "contains":
        if p.get("value") in (None, ""):
            raise InvalidRequestError("Podaj szukany tekst.")
    elif operator in ("in", "not_in"):
        values = p.get("value")
        if isinstance(values, str):
            # W liczbach całkowitych przecinek nie może być dziesiętny, więc też rozdziela
            separator = "[;,]" if dtype.is_integer() else ";"
            values = [v.strip() for v in re.split(separator, values) if v.strip()]
        if not values:
            raise InvalidRequestError("Podaj listę wartości rozdzielonych średnikami.")
        values = [_to_column_value(column, dtype, v) for v in values]
        if dtype.is_integer() and not all(isinstance(v, int) for v in values):
            raise InvalidRequestError(f"Kolumna '{column}' przyjmuje tylko liczby całkowite.")
        p["value"] = [float(v) for v in values] if dtype.is_float() else values
    else:
        p["value"] = _to_column_value(column, schema[column], p.get("value"))


def _normalize_fill(schema: pl.Schema, p: dict, columns: list):
    strategy = p.get("strategy", "constant")
    if strategy not in FILL_STRATEGIES:
        raise InvalidRequestError(f"Nieznany sposób uzupełniania '{strategy}'.")
    if not columns:
        raise InvalidRequestError("Wybierz kolumnę do uzupełnienia.")
    for column in columns:
        if strategy in ("mean", "median") and not schema[column].is_numeric():
            raise InvalidRequestError(
                f"Kolumna '{column}' nie jest liczbowa, więc nie ma średniej ani mediany."
            )
        if strategy == "constant":
            p["value"] = _to_column_value(column, schema[column], p.get("value"))


def validate_step(lf: pl.LazyFrame, step: dict) -> dict:
    """Normalizuje krok i sprawdza, czy da się go wykonać na danych."""
    step = normalize_step(lf.collect_schema(), step)
    try:
        result = apply_step(lf, step)
        result.head(50).collect()
        result.select(pl.len()).collect()
    except (pl.exceptions.PolarsError, TypeError, ValueError) as exc:
        raise InvalidRequestError(f"Nie można wykonać kroku: {exc}") from exc
    return step


def _fill_expr(column: str, strategy: str, value) -> pl.Expr:
    col = pl.col(column)
    if strategy == "mean":
        return col.fill_null(col.mean())
    if strategy == "median":
        return col.fill_null(col.median())
    if strategy == "mode":
        # Przy remisie wygrywa najmniejsza wartość, żeby wynik był powtarzalny
        return col.fill_null(col.drop_nulls().mode().sort().first())
    return col.fill_null(value)


def _is_text_to_boolean(p: dict) -> bool:
    # Polars nie rzutuje tekstu na Boolean, więc tłumaczymy słowa sami
    return p.get("target_type") == "Boolean" and p.get("source_type") == "String"


def join_suffix(left: pl.LazyFrame, right: pl.LazyFrame, params: dict) -> str:
    """Końcówka dla powtórzonych nazw, która nie koliduje z istniejącymi kolumnami."""
    left_names = set(left.collect_schema())
    right_names = set(right.collect_schema()) - {params.get("right_on")}
    taken = left_names | right_names
    number, suffix = 1, "_right"
    while any(name + suffix in taken for name in left_names & right_names):
        number += 1
        suffix = f"_right{number}"
    return suffix


def apply_step(lf: pl.LazyFrame, step: dict) -> pl.LazyFrame:
    t = step["type"]
    p = step["params"]

    if t == "drop_nulls":
        return lf.drop_nulls(subset=p.get("columns") or None)
    if t == "fill_null":
        strategy = p.get("strategy", "constant")
        return lf.with_columns(_fill_expr(c, strategy, p.get("value")) for c in _columns_of(p))
    if t == "drop_duplicates":
        # maintain_order: kolejne strony podglądu muszą mieć stałą kolejność
        return lf.unique(subset=p.get("columns") or None, keep="first", maintain_order=True)
    if t == "filter":
        return apply_filters(lf, [p])
    if t == "cast" and _is_text_to_boolean(p):
        words = pl.col(p["column"]).str.strip_chars().str.to_lowercase()
        return lf.with_columns(
            words.replace_strict(BOOLEAN_WORDS, default=None, return_dtype=pl.Boolean)
        )
    if t == "cast" and p["target_type"] in TYPE_MAP:
        return lf.with_columns(pl.col(p["column"]).cast(TYPE_MAP[p["target_type"]], strict=False))
    return lf


def apply_join(left: pl.LazyFrame, right: pl.LazyFrame, params: dict) -> pl.LazyFrame:
    """
    Raises:
        InvalidRequestError: brak klucza, nieznana kolumna albo niezgodne typy kluczy
    """
    how = params.get("how", "inner")
    left_on, right_on = params.get("left_on"), params.get("right_on")
    if how not in JOIN_TYPES:
        raise InvalidRequestError(f"Nieznany typ złączenia '{how}'.")
    if not left_on or not right_on:
        raise InvalidRequestError("Wybierz kolumny klucza po obu stronach.")

    left_schema, right_schema = left.collect_schema(), right.collect_schema()
    for column, schema, side in (
        (left_on, left_schema, "lewej"),
        (right_on, right_schema, "prawej"),
    ):
        if column not in schema:
            raise InvalidRequestError(f"Kolumny '{column}' nie ma w {side} tabeli.")
    if left_schema[left_on] != right_schema[right_on]:
        raise InvalidRequestError(
            f"Klucze mają różne typy: '{left_on}' to {left_schema[left_on]}, "
            f"a '{right_on}' to {right_schema[right_on]}. Zmień typ jednej z kolumn."
        )
    return left.join(
        right,
        left_on=left_on,
        right_on=right_on,
        how=JOIN_TYPES[how],
        coalesce=True,
        maintain_order="left",
        suffix=join_suffix(left, right, params),
    )


def _literal(value) -> str:
    """Zapis wartości w kodzie; repr(nan) i repr(inf) nie są poprawnym Pythonem."""
    if isinstance(value, float) and not math.isfinite(value):
        return f"float({str(value)!r})"
    if isinstance(value, list):
        return f"[{', '.join(map(_literal, value))}]"
    return repr(value)


def step_to_code(step: dict) -> str:
    """Linia kodu Polars wykonująca krok na zmiennej `lf`."""
    t, p = step["type"], step["params"]
    columns = _columns_of(p)

    if t == "drop_nulls":
        return f"lf = lf.drop_nulls(subset={columns or None!r})"
    if t == "drop_duplicates":
        return f"lf = lf.unique(subset={columns or None!r}, keep='first', maintain_order=True)"
    if t == "cast" and _is_text_to_boolean(p):
        return (
            f"lf = lf.with_columns(pl.col({p['column']!r}).str.strip_chars().str.to_lowercase()"
            f".replace_strict({BOOLEAN_WORDS!r}, default=None, return_dtype=pl.Boolean))"
        )
    if t == "cast":
        return (
            f"lf = lf.with_columns(pl.col({p['column']!r})"
            f".cast(pl.{p['target_type']}, strict=False))"
        )
    if t == "fill_null":
        strategy = p.get("strategy", "constant")
        exprs = []
        for c in columns:
            fill = {
                "mean": f"pl.col({c!r}).mean()",
                "median": f"pl.col({c!r}).median()",
                "mode": f"pl.col({c!r}).drop_nulls().mode().sort().first()",
            }.get(strategy, _literal(p.get("value")))
            exprs.append(f"pl.col({c!r}).fill_null({fill})")
        return f"lf = lf.with_columns({', '.join(exprs)})"

    column, value = f"pl.col({p['column']!r})", p.get("value")
    comparisons = {"eq": "==", "neq": "!=", "gt": ">", "gte": ">=", "lt": "<", "lte": "<="}
    operator = p["operator"]
    if operator in comparisons:
        condition = f"{column} {comparisons[operator]} {_literal(value)}"
    elif operator == "contains":
        condition = f"{column}.cast(pl.String).str.contains({str(value)!r}, literal=True)"
    elif operator in ("in", "not_in"):
        negation = "~" if operator == "not_in" else ""
        condition = f"{negation}{column}.is_in({_literal(value)})"
    else:
        condition = f"{column}.{'is_null' if operator == 'is_null' else 'is_not_null'}()"
    return f"lf = lf.filter({condition})"
