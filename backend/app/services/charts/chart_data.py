import time

import polars as pl

from app.exceptions import InvalidRequestError
from app.schemas.charts import ChartDataRequest
from app.services.charts.aggregation import (
    SAME_COL_VALUE_ALIAS,
    SIZE_COL_VALUE_ALIAS,
    aggregate_data,
    apply_filters,
    compute_summary,
)
from app.services.charts.binning import (
    DEFAULT_SCATTER_THRESHOLD,
    MAX_RAW_SCATTER_POINTS,
    bin_2d_lazy,
    sample_lazy_uniform,
)
from app.services.charts.downsampling import downsample_lttb
from app.services.charts.line_chart import AUTO_DOWNSAMPLE_POINTS

LINE_SERIES_TYPES = ("line", "area")
MAX_SERIES_GROUPS = 20
MAX_HEATMAP_DIM = 20
MAX_BOX_SAMPLES = 10000
MAX_BOX_CATEGORIES = 25


def _serialize_x(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, bool):
        return str(value)
    return value


def _should_downsample(req: ChartDataRequest, points: int) -> bool:
    if req.downsample is not None:
        return req.downsample
    chart_type = (req.chart_type or "bar").lower()
    return chart_type in LINE_SERIES_TYPES and points > AUTO_DOWNSAMPLE_POINTS


def _should_bin_scatter(req: ChartDataRequest, points: int) -> bool:
    if req.group_col or req.size_col:
        return False
    if req.bin_scatter is not None:
        return req.bin_scatter
    chart_type = (req.chart_type or "bar").lower()
    return chart_type == "scatter" and points > DEFAULT_SCATTER_THRESHOLD


def _resolve_sort_order(
    lf: pl.LazyFrame, req: ChartDataRequest, chart_type: str, effective_agg: str
) -> str:
    """
    Dla domyślnego sortowania ('none') porządkuje oś X rosnąco na wykresach liniowych
    oraz wtedy, gdy oś X jest liczbowa lub czasowa (zamiast kolejności wystąpienia).
    """
    if req.sort_order != "none" or effective_agg in ("none", "raw"):
        return req.sort_order
    if chart_type in LINE_SERIES_TYPES:
        return "alpha"
    dtype = lf.collect_schema().get(req.x_col)
    if dtype is not None and (dtype.is_numeric() or dtype.is_temporal()):
        return "alpha"
    return req.sort_order


def _build_grouped_series(
    df_agg: pl.DataFrame,
    req: ChartDataRequest,
    eff_group: str,
    val_col: str,
    has_sizes: bool,
    apply_head_limit: bool = True,
) -> list[dict]:
    totals = (
        df_agg.group_by(eff_group)
        .agg(pl.col(val_col).abs().sum().alias("__total__"))
        .sort("__total__", descending=True)
        .head(MAX_SERIES_GROUPS)
    )
    top_groups = totals[eff_group].to_list()

    series: list[dict] = []
    for g_val in top_groups:
        sub = df_agg.filter(pl.col(eff_group) == g_val)
        if apply_head_limit and req.limit and req.limit > 0:
            sub = sub.head(req.limit)
        sx = [_serialize_x(v) for v in sub[req.x_col].to_list()]
        sy = [float(v) if v is not None else 0.0 for v in sub[val_col].to_list()]
        s_sizes = (
            [float(v) if v is not None else 0.0 for v in sub[SIZE_COL_VALUE_ALIAS].to_list()]
            if has_sizes
            else None
        )
        series.append(
            {
                "name": str(g_val),
                "x": sx,
                "y": sy,
                "sizes": s_sizes,
            }
        )
    return series


def _build_heatmap_matrix(
    lf: pl.LazyFrame,
    req: ChartDataRequest,
    filters: list[dict] | None,
    eff_group: str | None,
) -> dict:
    schema = lf.collect_schema()
    if req.x_col not in schema:
        raise InvalidRequestError(f"Kolumna grupująca '{req.x_col}' nie istnieje w zbiorze.")
    if req.y_col not in schema:
        raise InvalidRequestError(f"Kolumna wartości '{req.y_col}' nie istnieje w zbiorze.")
    if eff_group and eff_group not in schema:
        raise InvalidRequestError(f"Kolumna serii/koloru '{eff_group}' nie istnieje w zbiorze.")

    if filters:
        lf = apply_filters(lf, filters)

    row_col = eff_group if eff_group else req.y_col
    use_measure = bool(eff_group)
    agg_norm = (req.aggregation or "sum").lower()

    if row_col == req.x_col:
        row_alias = "__hm_row__"
        lf = lf.with_columns(pl.col(row_col).alias(row_alias))
    else:
        row_alias = row_col

    val_alias = "__hm_val__"
    if use_measure and agg_norm not in ("count", "none", "raw"):
        lf = lf.with_columns(pl.col(req.y_col).cast(pl.Float64, strict=False))
        lf = lf.drop_nulls(subset=list(dict.fromkeys([req.x_col, row_alias, req.y_col])))
        expr_map = {
            "sum": pl.col(req.y_col).sum(),
            "mean": pl.col(req.y_col).mean(),
            "min": pl.col(req.y_col).min(),
            "max": pl.col(req.y_col).max(),
            "median": pl.col(req.y_col).median(),
        }
        agg_expr = expr_map.get(agg_norm, pl.col(req.y_col).sum()).alias(val_alias)
        value_label = f"{agg_norm.upper()} ({req.y_col})"
    else:
        lf = lf.drop_nulls(subset=list(dict.fromkeys([req.x_col, row_alias])))
        agg_expr = pl.len().alias(val_alias)
        value_label = "Liczność"

    grouped = lf.group_by([req.x_col, row_alias]).agg(agg_expr).collect()
    if len(grouped) == 0:
        return {
            "x": [],
            "y": [],
            "z": [],
            "y_axis_label": row_col,
            "value_label": value_label,
        }

    x_cap = req.limit if (req.limit and req.limit > 0) else MAX_HEATMAP_DIM
    top_x_df = (
        grouped.group_by(req.x_col)
        .agg(pl.col(val_alias).abs().sum().alias("__s__"))
        .sort("__s__", descending=True)
        .head(x_cap)
    )
    if req.sort_order == "alpha":
        top_x_df = top_x_df.sort(req.x_col)

    top_y_df = (
        grouped.group_by(row_alias)
        .agg(pl.col(val_alias).abs().sum().alias("__s__"))
        .sort("__s__", descending=True)
        .head(MAX_HEATMAP_DIM)
    )

    x_labels = [str(_serialize_x(v)) for v in top_x_df[req.x_col].to_list()]
    y_labels = [str(_serialize_x(v)) for v in top_y_df[row_alias].to_list()]

    cell_map: dict[tuple[str, str], float] = {}
    for row in grouped.iter_rows(named=True):
        kx = str(_serialize_x(row[req.x_col]))
        ky = str(_serialize_x(row[row_alias]))
        v = row[val_alias]
        cell_map[(kx, ky)] = round(float(v), 4) if v is not None else 0.0

    z_matrix = [[cell_map.get((xl, yl), 0.0) for xl in x_labels] for yl in y_labels]

    return {
        "x": x_labels,
        "y": y_labels,
        "z": z_matrix,
        "y_axis_label": row_col,
        "value_label": value_label,
    }


def _validate_chart_columns(
    schema: pl.Schema,
    x_col: str,
    y_col: str,
    eff_group: str | None,
    size_col: str | None,
) -> None:
    if x_col not in schema:
        raise InvalidRequestError(f"Kolumna grupująca '{x_col}' nie istnieje w zbiorze.")
    if y_col not in schema:
        raise InvalidRequestError(f"Kolumna wartości '{y_col}' nie istnieje w zbiorze.")
    if eff_group and eff_group not in schema:
        raise InvalidRequestError(f"Kolumna serii/koloru '{eff_group}' nie istnieje w zbiorze.")
    if size_col and size_col not in schema:
        raise InvalidRequestError(f"Kolumna rozmiaru '{size_col}' nie istnieje w zbiorze.")


def _prepare_raw_points_lf(
    lf: pl.LazyFrame,
    schema: pl.Schema,
    x_col: str,
    y_col: str,
    eff_group: str | None,
    size_col: str | None,
) -> tuple[pl.LazyFrame, str]:
    group_keys = [x_col, eff_group] if eff_group else [x_col]
    out_y_col = SAME_COL_VALUE_ALIAS if y_col in group_keys else y_col

    y_expr = (
        pl.col(y_col)
        if schema[y_col].is_numeric()
        else pl.col(y_col).cast(pl.Float64, strict=False)
    )
    y_finite = pl.when(y_expr.cast(pl.Float64, strict=False).is_finite()).then(
        y_expr.cast(pl.Float64, strict=False)
    )

    select_exprs = [pl.col(k) for k in group_keys]
    select_exprs.append(y_finite.alias(out_y_col))

    if size_col:
        select_exprs.append(
            pl.col(size_col)
            .cast(pl.Float64, strict=False)
            .fill_null(0.0)
            .alias(SIZE_COL_VALUE_ALIAS)
        )

    subset_cols = list(dict.fromkeys([*group_keys, out_y_col]))
    return lf.select(select_exprs).drop_nulls(subset=subset_cols), out_y_col


def _streaming_summary(lf: pl.LazyFrame, val_col: str) -> tuple[int, dict]:
    row = (
        lf.select(
            n=pl.len(),
            total_sum=pl.col(val_col).sum(),
            mean=pl.col(val_col).mean(),
            min_val=pl.col(val_col).min(),
            max_val=pl.col(val_col).max(),
        )
        .collect(engine="streaming")
        .row(0, named=True)
    )
    n = int(row["n"] or 0)
    if n == 0:
        return 0, {
            "categories_count": 0,
            "total_sum": 0.0,
            "mean": 0.0,
            "min": 0.0,
            "max": 0.0,
        }
    return n, {
        "categories_count": n,
        "total_sum": float(row["total_sum"]) if row["total_sum"] is not None else 0.0,
        "mean": float(row["mean"]) if row["mean"] is not None else 0.0,
        "min": float(row["min_val"]) if row["min_val"] is not None else 0.0,
        "max": float(row["max_val"]) if row["max_val"] is not None else 0.0,
    }


def _build_streaming_scatter_or_box(
    lf: pl.LazyFrame,
    req: ChartDataRequest,
    chart_type: str,
    filters: list[dict] | None,
    eff_group: str | None,
    start_time: float,
) -> dict:
    """
    Obsługuje wykresy operujące na surowych obserwacjach (`scatter` oraz `box`) w trybie
    strumieniowym Polars (`engine="streaming"`), dzięki czemu zbiory rzędu 70+ mln wierszy
    są binowane lub próbkowane w Ruście bez materializowania milionów obiektów w Pythonie.
    """
    schema = lf.collect_schema()
    is_box = chart_type == "box"
    size_col = None if is_box else req.size_col
    _validate_chart_columns(schema, req.x_col, req.y_col, eff_group, size_col)

    if filters:
        lf = apply_filters(lf, filters)

    # 1. Ścieżka natywnego, strumieniowego 2D Binningu dla dużego scattera bez grup/rozmiaru
    if (
        not is_box
        and not eff_group
        and not size_col
        and not req.limit
        and schema[req.x_col].is_numeric()
    ):
        x_raw = pl.col(req.x_col).cast(pl.Float64, strict=False)
        y_raw = pl.col(req.y_col).cast(pl.Float64, strict=False)
        clean_xy = lf.select(
            pl.when(x_raw.is_finite()).then(x_raw).alias("__x__"),
            pl.when(y_raw.is_finite()).then(y_raw).alias("__y__"),
        ).drop_nulls()
        bounds = (
            clean_xy.select(
                n=pl.len(),
                x_min=pl.col("__x__").min(),
                x_max=pl.col("__x__").max(),
                y_min=pl.col("__y__").min(),
                y_max=pl.col("__y__").max(),
                y_sum=pl.col("__y__").sum(),
                y_mean=pl.col("__y__").mean(),
            )
            .collect(engine="streaming")
            .row(0, named=True)
        )
        total_n = int(bounds["n"] or 0)
        if _should_bin_scatter(req, total_n) and total_n > 0:
            cats, vals, counts, binning_meta = bin_2d_lazy(
                lf,
                req.x_col,
                req.y_col,
                n_bins=req.n_bins or 50,
                precomputed_bounds=bounds,
            )
            summary = {
                "categories_count": total_n,
                "total_sum": float(bounds["y_sum"] or 0.0),
                "mean": float(bounds["y_mean"] or 0.0),
                "min": float(bounds["y_min"] or 0.0),
                "max": float(bounds["y_max"] or 0.0),
            }
            meta = {
                "file_id": req.file_id,
                "x_col": req.x_col,
                "y_col": req.y_col,
                "group_col": None,
                "size_col": None,
                "series_count": 1,
                "aggregation": req.aggregation or "raw",
                "chart_type": "scatter",
                "sort_order": req.sort_order,
                "limit": req.limit,
                "filters_applied": len(req.filters) if req.filters else 0,
                "returned_rows": len(cats),
                "summary": summary,
                "downsampling": {
                    "downsampled": False,
                    "algorithm": "none",
                    "original_points": total_n,
                    "points_count": len(cats),
                    "threshold": req.downsample_threshold or 1000,
                },
                "binning": binning_meta,
                "execution_time_ms": round((time.perf_counter() - start_time) * 1000, 2),
            }
            return {
                "x": cats,
                "y": vals,
                "heatmap": None,
                "sizes": None,
                "series": None,
                "counts": counts,
                "meta": meta,
                "summary": summary,
                "rows_count": len(cats),
            }

    # 2. Strumieniowe przygotowanie punktów z bezpiecznym limitem próbkowania w Polars
    raw_lf, val_col = _prepare_raw_points_lf(lf, schema, req.x_col, req.y_col, eff_group, size_col)

    if is_box:
        cat_cap = req.limit if (req.limit and req.limit > 0) else MAX_BOX_CATEGORIES
        top_cats_df = (
            raw_lf.group_by(req.x_col)
            .len()
            .sort("len", descending=True)
            .head(cat_cap)
            .collect(engine="streaming")
        )
        top_cats = top_cats_df[req.x_col].to_list()
        if top_cats:
            raw_lf = raw_lf.filter(pl.col(req.x_col).is_in(top_cats))

    total_n, summary = _streaming_summary(raw_lf, val_col)

    max_cap = (
        MAX_BOX_SAMPLES
        if is_box
        else (req.limit if (req.limit and req.limit > 0) else MAX_RAW_SCATTER_POINTS)
    )
    sampled = False

    if not is_box and req.sort_order in ("desc", "asc", "alpha"):
        if req.sort_order == "desc":
            raw_lf = raw_lf.sort(by=val_col, descending=True)
        elif req.sort_order == "asc":
            raw_lf = raw_lf.sort(by=val_col, descending=False)
        else:
            raw_lf = raw_lf.sort(by=req.x_col, descending=False)

    if not is_box and req.limit and req.limit > 0:
        raw_lf = raw_lf.limit(req.limit)
    elif total_n > max_cap:
        raw_lf = sample_lazy_uniform(raw_lf, total_n, max_cap)
        sampled = True

    df_agg = raw_lf.collect(engine="streaming")
    has_sizes = SIZE_COL_VALUE_ALIAS in df_agg.columns

    cats = [_serialize_x(v) for v in df_agg[req.x_col].to_list()]
    vals = [float(v) if v is not None else 0.0 for v in df_agg[val_col].to_list()]
    sizes = (
        [float(v) if v is not None else 0.0 for v in df_agg[SIZE_COL_VALUE_ALIAS].to_list()]
        if has_sizes
        else None
    )
    series = (
        _build_grouped_series(df_agg, req, eff_group, val_col, has_sizes, apply_head_limit=False)
        if eff_group
        else None
    )

    downsampling_meta = {
        "downsampled": sampled,
        "algorithm": "uniform_hash" if sampled else "none",
        "original_points": total_n,
        "points_count": len(cats),
        "threshold": max_cap,
    }
    meta = {
        "file_id": req.file_id,
        "x_col": req.x_col,
        "y_col": req.y_col,
        "group_col": eff_group,
        "size_col": size_col,
        "series_count": len(series) if series else 1,
        "aggregation": "raw" if is_box else (req.aggregation or "raw"),
        "chart_type": chart_type,
        "sort_order": req.sort_order,
        "limit": req.limit,
        "filters_applied": len(req.filters) if req.filters else 0,
        "returned_rows": len(cats),
        "summary": summary,
        "downsampling": downsampling_meta,
        "binning": {"binned": False, "algorithm": "none"},
        "execution_time_ms": round((time.perf_counter() - start_time) * 1000, 2),
    }
    return {
        "x": cats,
        "y": vals,
        "heatmap": None,
        "sizes": sizes,
        "series": series,
        "counts": None,
        "meta": meta,
        "summary": summary,
        "rows_count": len(cats),
    }


def build_chart_data(lf: pl.LazyFrame, req: ChartDataRequest) -> dict:
    """
    Zagregowane lub surowe dane wykresu w JSON dla interaktywnego frontendu (Plotly.js),
    z obsługą wieloseryjnego grupowania, rozmiaru, macierzy 2D Heatmap oraz wykresów Box.
    """
    start_time = time.perf_counter()
    chart_type = (req.chart_type or "bar").lower()
    filters = [f.model_dump() for f in req.filters] if req.filters else None
    eff_group = req.group_col if (req.group_col and req.group_col != req.x_col) else None

    if chart_type == "heatmap":
        hm = _build_heatmap_matrix(lf, req, filters, eff_group)
        flat_vals = [val for row in hm["z"] for val in row]
        summary = {
            "categories_count": len(hm["x"]) * len(hm["y"]),
            "total_sum": float(sum(flat_vals)) if flat_vals else 0.0,
            "mean": float(sum(flat_vals) / len(flat_vals)) if flat_vals else 0.0,
            "min": float(min(flat_vals)) if flat_vals else 0.0,
            "max": float(max(flat_vals)) if flat_vals else 0.0,
        }
        meta = {
            "file_id": req.file_id,
            "x_col": req.x_col,
            "y_col": req.y_col,
            "group_col": eff_group,
            "size_col": None,
            "series_count": len(hm["y"]),
            "aggregation": req.aggregation,
            "chart_type": "heatmap",
            "sort_order": req.sort_order,
            "limit": req.limit,
            "filters_applied": len(req.filters) if req.filters else 0,
            "returned_rows": len(flat_vals),
            "summary": summary,
            "downsampling": {
                "downsampled": False,
                "algorithm": "none",
                "original_points": len(flat_vals),
                "points_count": len(flat_vals),
                "threshold": req.downsample_threshold or 1000,
            },
            "binning": {"binned": False, "algorithm": "none"},
            "execution_time_ms": round((time.perf_counter() - start_time) * 1000, 2),
        }
        return {
            "x": hm["x"],
            "y": flat_vals,
            "heatmap": hm,
            "sizes": None,
            "series": None,
            "counts": None,
            "meta": meta,
            "summary": summary,
            "rows_count": len(flat_vals),
        }

    is_box = chart_type == "box"
    agg_lower = (req.aggregation or "sum").lower()
    if is_box or (chart_type == "scatter" and agg_lower in ("none", "raw")):
        return _build_streaming_scatter_or_box(lf, req, chart_type, filters, eff_group, start_time)

    effective_agg = req.aggregation
    effective_limit = req.limit
    effective_sort = _resolve_sort_order(lf, req, chart_type, effective_agg or "sum")

    df_agg = aggregate_data(
        lf=lf,
        x_col=req.x_col,
        y_col=req.y_col,
        aggregation=effective_agg,
        sort_order=effective_sort,
        limit=effective_limit,
        filters=filters,
        group_col=eff_group,
        size_col=req.size_col,
    )

    val_col = SAME_COL_VALUE_ALIAS if SAME_COL_VALUE_ALIAS in df_agg.columns else req.y_col
    has_sizes = SIZE_COL_VALUE_ALIAS in df_agg.columns

    cats = [_serialize_x(v) for v in df_agg[req.x_col].to_list()]
    vals = [float(v) if v is not None else 0.0 for v in df_agg[val_col].to_list()]
    sizes = (
        [float(v) if v is not None else 0.0 for v in df_agg[SIZE_COL_VALUE_ALIAS].to_list()]
        if has_sizes
        else None
    )
    summary = compute_summary(df_agg, req.y_col)

    series = (
        _build_grouped_series(df_agg, req, eff_group, val_col, has_sizes, apply_head_limit=True)
        if eff_group
        else None
    )

    threshold = req.downsample_threshold or 1000
    downsampling_meta = {
        "downsampled": False,
        "algorithm": "none",
        "original_points": len(cats),
        "points_count": len(cats),
        "threshold": threshold,
    }

    counts = None
    binning_meta = {
        "binned": False,
        "algorithm": "none",
    }
    if (
        not eff_group
        and not has_sizes
        and _should_downsample(req, len(cats))
        and len(cats) > threshold
    ):
        cats, vals, downsampling_meta = downsample_lttb(cats, vals, threshold=threshold)

    meta = {
        "file_id": req.file_id,
        "x_col": req.x_col,
        "y_col": req.y_col,
        "group_col": eff_group,
        "size_col": req.size_col,
        "series_count": len(series) if series else 1,
        "aggregation": effective_agg,
        "chart_type": chart_type,
        "sort_order": req.sort_order,
        "limit": req.limit,
        "filters_applied": len(req.filters) if req.filters else 0,
        "returned_rows": len(cats),
        "summary": summary,
        "downsampling": downsampling_meta,
        "binning": binning_meta,
        "execution_time_ms": round((time.perf_counter() - start_time) * 1000, 2),
    }

    return {
        "x": cats,
        "y": vals,
        "heatmap": None,
        "sizes": sizes,
        "series": series,
        "counts": counts,
        "meta": meta,
        "summary": summary,
        "rows_count": len(cats),
    }
