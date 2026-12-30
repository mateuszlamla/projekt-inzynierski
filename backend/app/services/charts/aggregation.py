from typing import Any

import polars as pl

from app.exceptions import InvalidRequestError

AGGREGATION_LABELS = {
    "sum": "Suma",
    "mean": "Średnia",
    "count": "Liczność",
    "min": "Minimum",
    "max": "Maksimum",
    "median": "Mediana",
}

SAME_COL_VALUE_ALIAS = "__agg_value__"
SIZE_COL_VALUE_ALIAS = "__size_value__"


def apply_filters(
    lf: pl.LazyFrame,
    filters: list[dict[str, Any]] | None = None,
) -> pl.LazyFrame:
    """
    Aplikuje listę filtrów na pl.LazyFrame.
    Obsługiwane operatory:
      - 'eq', '==': równe
      - 'neq', '!=': różne
      - 'gt', '>': większe niż
      - 'gte', '>=': większe bądź równe
      - 'lt', '<': mniejsze niż
      - 'lte', '<=': mniejsze bądź równe
      - 'contains', 'like': zawiera podciąg (tekst)
      - 'in': znajduje się na liście wartości
      - 'not_in': nie znajduje się na liście wartości
      - 'is_null', 'null': wartość pusta
      - 'not_null': wartość niepusta
    """
    if not filters:
        return lf

    schema = lf.collect_schema()

    for f in filters:
        if hasattr(f, "model_dump"):
            f_data = f.model_dump()
        elif hasattr(f, "dict"):
            f_data = f.dict()
        elif isinstance(f, dict):
            f_data = f
        else:
            continue

        col_name = f_data.get("column")
        op = str(f_data.get("operator", "eq")).lower()
        val = f_data.get("value")

        if not col_name or col_name not in schema:
            continue

        dtype = schema[col_name]
        col_expr = pl.col(col_name)

        # Bezpieczna konwersja typów dla porównań numerycznych
        if (
            dtype.is_numeric()
            and val is not None
            and op not in ["in", "not_in", "is_null", "not_null", "contains", "like"]
        ):
            try:
                val = float(val) if "." in str(val) else int(val)
            except (ValueError, TypeError):
                pass

        if op in ["eq", "=="]:
            lf = lf.filter(col_expr == val)
        elif op in ["neq", "!="]:
            lf = lf.filter(col_expr != val)
        elif op in ["gt", ">"]:
            lf = lf.filter(col_expr > val)
        elif op in ["gte", ">="]:
            lf = lf.filter(col_expr >= val)
        elif op in ["lt", "<"]:
            lf = lf.filter(col_expr < val)
        elif op in ["lte", "<="]:
            lf = lf.filter(col_expr <= val)
        elif op in ["contains", "like"]:
            lf = lf.filter(col_expr.cast(pl.String).str.contains(str(val), literal=True))
        elif op == "in":
            val_list = val if isinstance(val, (list, tuple, set)) else [val]
            if dtype.is_numeric():
                clean_vals = []
                for v in val_list:
                    try:
                        clean_vals.append(float(v) if "." in str(v) else int(v))
                    except (ValueError, TypeError):
                        clean_vals.append(v)
                val_list = clean_vals
            lf = lf.filter(col_expr.is_in(val_list))
        elif op == "not_in":
            val_list = val if isinstance(val, (list, tuple, set)) else [val]
            if dtype.is_numeric():
                clean_vals = []
                for v in val_list:
                    try:
                        clean_vals.append(float(v) if "." in str(v) else int(v))
                    except (ValueError, TypeError):
                        clean_vals.append(v)
                val_list = clean_vals
            lf = lf.filter(~col_expr.is_in(val_list))
        elif op in ["is_null", "null"]:
            lf = lf.filter(col_expr.is_null())
        elif op == "not_null":
            lf = lf.filter(col_expr.is_not_null())

    return lf


def aggregate_data(
    lf: pl.LazyFrame,
    x_col: str,
    y_col: str,
    aggregation: str = "sum",
    sort_order: str = "none",
    limit: int | None = None,
    filters: list[dict[str, Any]] | None = None,
    group_col: str | None = None,
    size_col: str | None = None,
) -> pl.DataFrame:
    """
    Wykonuje filtrowanie, grupowanie (w tym wieloseryjne group_col i rozmiar size_col)
    oraz agregację danych w silniku Polars przy użyciu LazyFrame.
    """
    schema = lf.collect_schema()
    if x_col not in schema:
        raise InvalidRequestError(f"Kolumna grupująca '{x_col}' nie istnieje w zbiorze.")
    if y_col not in schema:
        raise InvalidRequestError(f"Kolumna wartości '{y_col}' nie istnieje w zbiorze.")
    if group_col and group_col not in schema:
        raise InvalidRequestError(f"Kolumna serii/koloru '{group_col}' nie istnieje w zbiorze.")
    if size_col and size_col not in schema:
        raise InvalidRequestError(f"Kolumna rozmiaru '{size_col}' nie istnieje w zbiorze.")

    # 1. Zastosowanie filtrów przed przetwarzaniem
    if filters:
        lf = apply_filters(lf, filters)

    eff_group = group_col if (group_col and group_col != x_col) else None
    group_keys = [x_col, eff_group] if eff_group else [x_col]

    agg_norm = (aggregation or "sum").lower()
    out_y_col = SAME_COL_VALUE_ALIAS if y_col in group_keys else y_col

    # 2. Obsługa wykresów surowych (brak agregacji, np. scatter plot)
    if agg_norm in ["none", "raw"]:
        dtype = schema[y_col]
        if not dtype.is_numeric():
            lf = lf.with_columns(pl.col(y_col).cast(pl.Float64, strict=False))
        subset_cols = list(dict.fromkeys([*group_keys, y_col]))
        lf = lf.drop_nulls(subset=subset_cols)

        if sort_order == "desc":
            lf = lf.sort(by=y_col, descending=True)
        elif sort_order == "asc":
            lf = lf.sort(by=y_col, descending=False)
        elif sort_order == "alpha":
            lf = lf.sort(by=x_col, descending=False)

        if limit and limit > 0:
            lf = lf.limit(limit)

        select_exprs = [pl.col(k) for k in group_keys]
        if out_y_col == SAME_COL_VALUE_ALIAS:
            select_exprs.append(pl.col(y_col).alias(out_y_col))
        else:
            select_exprs.append(pl.col(y_col))

        if size_col:
            select_exprs.append(
                pl.col(size_col)
                .cast(pl.Float64, strict=False)
                .fill_null(0.0)
                .alias(SIZE_COL_VALUE_ALIAS)
            )

        return lf.select(select_exprs).collect()

    # 3. Przygotowanie kolumn i czyszczenie braków (nulls) pod agregację
    if agg_norm != "count":
        dtype = schema[y_col]
        if not dtype.is_numeric():
            lf = lf.with_columns(pl.col(y_col).cast(pl.Float64, strict=False))
        subset_cols = list(dict.fromkeys([*group_keys, y_col]))
        lf = lf.drop_nulls(subset=subset_cols)
    else:
        lf = lf.drop_nulls(subset=group_keys)

    # 4. Definicja wyrażeń agregujących w Polars
    agg_expressions = {
        "sum": pl.col(y_col).sum().alias(out_y_col),
        "mean": pl.col(y_col).mean().alias(out_y_col),
        "count": pl.col(y_col).count().alias(out_y_col),
        "min": pl.col(y_col).min().alias(out_y_col),
        "max": pl.col(y_col).max().alias(out_y_col),
        "median": pl.col(y_col).median().alias(out_y_col),
    }
    agg_list = [agg_expressions.get(agg_norm, pl.col(y_col).sum().alias(out_y_col))]

    if size_col:
        size_src = (
            pl.col(size_col)
            if agg_norm == "count"
            else pl.col(size_col).cast(pl.Float64, strict=False)
        )
        size_expressions = {
            "sum": size_src.sum(),
            "mean": size_src.mean(),
            "count": size_src.count(),
            "min": size_src.min(),
            "max": size_src.max(),
            "median": size_src.median(),
        }
        agg_list.append(
            size_expressions.get(agg_norm, size_src.sum())
            .fill_null(0.0)
            .alias(SIZE_COL_VALUE_ALIAS)
        )

    # 5. Wykonanie operacji grupowania (maintain_order zapobiega losowej kolejności hash-tabeli)
    grouped_lf = lf.group_by(group_keys, maintain_order=True).agg(agg_list)

    # 6. Sortowanie
    if sort_order == "desc":
        grouped_lf = grouped_lf.sort(by=out_y_col, descending=True)
    elif sort_order == "asc":
        grouped_lf = grouped_lf.sort(by=out_y_col, descending=False)
    elif sort_order == "alpha":
        grouped_lf = grouped_lf.sort(by=group_keys, descending=False)
    elif eff_group:
        grouped_lf = grouped_lf.sort(by=group_keys)

    # 7. Ograniczenie liczby wierszy (limit dla pojedynczej serii)
    if limit and limit > 0 and not eff_group:
        grouped_lf = grouped_lf.limit(limit)

    return grouped_lf.collect()


def compute_summary(df: pl.DataFrame, y_col: str) -> dict[str, Any]:
    """
    Oblicza podsumowanie statystyczne bezpośrednio w Polars bez narzutu Pandas.
    """
    if len(df) == 0:
        return {
            "categories_count": 0,
            "total_sum": 0.0,
            "mean": 0.0,
            "min": 0.0,
            "max": 0.0,
        }

    target_col = SAME_COL_VALUE_ALIAS if SAME_COL_VALUE_ALIAS in df.columns else y_col
    s = df[target_col]
    total_sum = s.sum()
    mean_val = s.mean()
    min_val = s.min()
    max_val = s.max()

    return {
        "categories_count": len(df),
        "total_sum": float(total_sum) if total_sum is not None else 0.0,
        "mean": float(mean_val) if mean_val is not None else 0.0,
        "min": float(min_val) if min_val is not None else 0.0,
        "max": float(max_val) if max_val is not None else 0.0,
    }
