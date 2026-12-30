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
from app.services.charts.binning import DEFAULT_SCATTER_THRESHOLD, bin_2d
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
    effective_agg = "raw" if is_box else req.aggregation
    effective_limit = None if is_box else req.limit
    effective_sort = (
        "none" if is_box else _resolve_sort_order(lf, req, chart_type, effective_agg or "sum")
    )

    df_agg = aggregate_data(
        lf=lf,
        x_col=req.x_col,
        y_col=req.y_col,
        aggregation=effective_agg,
        sort_order=effective_sort,
        limit=effective_limit,
        filters=filters,
        group_col=eff_group,
        size_col=None if is_box else req.size_col,
    )

    if is_box and len(df_agg) > 0:
        cat_cap = req.limit if (req.limit and req.limit > 0) else MAX_BOX_CATEGORIES
        top_cats = (
            df_agg.group_by(req.x_col)
            .len()
            .sort("len", descending=True)
            .head(cat_cap)[req.x_col]
            .to_list()
        )
        df_agg = df_agg.filter(pl.col(req.x_col).is_in(top_cats))
        if len(df_agg) > MAX_BOX_SAMPLES:
            df_agg = df_agg.sample(n=MAX_BOX_SAMPLES, seed=42)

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
        _build_grouped_series(
            df_agg, req, eff_group, val_col, has_sizes, apply_head_limit=not is_box
        )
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
        not is_box
        and not eff_group
        and not has_sizes
        and _should_downsample(req, len(cats))
        and len(cats) > threshold
    ):
        cats, vals, downsampling_meta = downsample_lttb(cats, vals, threshold=threshold)
    elif _should_bin_scatter(req, len(cats)):
        cats, vals, counts, binning_meta = bin_2d(cats, vals, n_bins=req.n_bins or 50)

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
