"""
Wspólne elementy analiz statystycznych: walidacja kolumn, przygotowanie danych i postać wyniku.

Każda analiza zwraca surowe wartości (dla API i testów) oraz pola do pokazania użytkownikowi,
takie same w oknie węzła, w raporcie PDF i w zestawieniu dla modelu językowego:
    interpretation  1-3 zdania interpretacji według stałych reguł (bez modelu językowego)
    metrics         [{"label", "value"}], wartości już sformatowane po polsku
    tables          [{"title", "headers", "rows"}], pierwsza kolumna to nazwa wiersza
    warnings        zastrzeżenia do wyniku, np. niespełnione założenia testu
    image           wykres PNG w base64
"""

import importlib
import math
from types import ModuleType
from typing import Any

import polars as pl

from app.exceptions import InvalidRequestError, ServiceUnavailableError
from app.services.formatting import MISSING, format_number

# Poziom istotności używany w interpretacjach
ALPHA = 0.05


def load_library(module: str) -> ModuleType:
    """
    Import przy pierwszym użyciu: na części maszyn z Windowsem AppLocker/WDAC blokuje SciPy
    i scikit-learn, a reszta API powinna tam działać także poza Dockerem.
    """
    try:
        return importlib.import_module(module)
    except (ImportError, OSError) as exc:
        raise ServiceUnavailableError(
            f"Analiza jest niedostępna: nie można załadować biblioteki {module.split('.')[0]}. "
            "Uruchom backend w Dockerze."
        ) from exc


def require_columns(schema: pl.Schema, columns: list[str]) -> None:
    unknown = [c for c in columns if c not in schema]
    if unknown:
        raise InvalidRequestError(f"Kolumny nie istnieją w zbiorze danych: {', '.join(unknown)}")


def resolve_numeric_columns(lf: pl.LazyFrame, columns: list[str] | None) -> list[str]:
    """Wskazane kolumny bez powtórzeń albo, dla None, wszystkie liczbowe."""
    schema = lf.collect_schema()
    if columns is None:
        return [c for c in schema.names() if schema[c].is_numeric()]
    columns = list(dict.fromkeys(columns))
    require_columns(schema, columns)
    other = [c for c in columns if not schema[c].is_numeric()]
    if other:
        raise InvalidRequestError(f"Analiza wymaga kolumn liczbowych: {', '.join(other)}")
    return columns


def finite(col: str) -> pl.Expr:
    """Kolumna jako Float64, w której NaN i nieskończoności są brakami danych."""
    value = pl.col(col).cast(pl.Float64, strict=False)
    return pl.when(value.is_finite()).then(value).otherwise(None).alias(col)


def number_or_none(value: Any) -> float | None:
    """Liczba bezpieczna dla JSON: NaN i nieskończoność zamienione na None."""
    value = float(value)
    return value if math.isfinite(value) else None


def format_p(p: float | None) -> str:
    if p is None:
        return MISSING
    return "< 0,001" if p < 0.001 else format_number(float(p))


def p_text(p: float) -> str:
    """Zapis w zdaniu: 'p < 0,001' albo 'p = 0,032'."""
    text = format_p(p)
    return f"p {text}" if text.startswith("<") else f"p = {text}"


def format_precise(value: float | None) -> str:
    """
    Jak format_number, ale małe liczby zachowują trzy cyfry znaczące: 0,000412 zamiast 0.
    Potrzebne np. dla nachylenia, gdy kolumny mają bardzo różne skale.
    """
    if value is None or value == 0 or abs(value) >= 0.1:
        return format_number(value)
    decimals = 2 - math.floor(math.log10(abs(value)))
    return format_number(value, min(decimals, 12))


def format_interval(low: float | None, high: float | None) -> str:
    if low is None or high is None:
        return MISSING
    return f"od {format_precise(low)} do {format_precise(high)}"


def metric(label: str, value: Any) -> dict[str, str]:
    return {"label": label, "value": format_number(value)}


def table(title: str, headers: list[str], rows: list[list[Any]]) -> dict[str, Any]:
    return {
        "title": title,
        "headers": headers,
        "rows": [[format_number(cell) for cell in row] for row in rows],
    }
