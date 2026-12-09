import time

import polars as pl

from app.schemas.charts import ChartDataRequest
from app.services.charts.aggregation import (
    SAME_COL_VALUE_ALIAS,
    SIZE_COL_VALUE_ALIAS,
    aggregate_data,
    compute_summary,
)
from app.services.charts.binning import DEFAULT_SCATTER_THRESHOLD, bin_2d
from app.services.charts.downsampling import downsample_lttb
from app.services.charts.line_chart import AUTO_DOWNSAMPLE_POINTS

LINE_SERIES_TYPES = ("line", "area")
MAX_SERIES_GROUPS = 20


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


def _build_grouped_series(
    df_agg: pl.DataFrame,
    req: ChartDataRequest,
    eff_group: str,
    val_col: str,
    has_sizes: bool,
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
        if req.limit and req.limit > 0:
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


def build_chart_data(lf: pl.LazyFrame, req: ChartDataRequest) -> dict:
    """
    Zagregowane lub surowe dane wykresu w JSON dla interaktywnego frontendu (Plotly.js),
    z obsługą wieloseryjnego grupowania (group_col) oraz kodowania rozmiaru (size_col).
    """
    start_time = time.perf_counter()
    filters = [f.model_dump() for f in req.filters] if req.filters else None
    eff_group = req.group_col if (req.group_col and req.group_col != req.x_col) else None

    df_agg = aggregate_data(
        lf=lf,
        x_col=req.x_col,
        y_col=req.y_col,
        aggregation=req.aggregation,
        sort_order=req.sort_order,
        limit=req.limit,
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
        _build_grouped_series(df_agg, req, eff_group, val_col, has_sizes) if eff_group else None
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
    elif _should_bin_scatter(req, len(cats)):
        cats, vals, counts, binning_meta = bin_2d(cats, vals, n_bins=req.n_bins or 50)

    meta = {
        "file_id": req.file_id,
        "x_col": req.x_col,
        "y_col": req.y_col,
        "group_col": eff_group,
        "size_col": req.size_col,
        "series_count": len(series) if series else 1,
        "aggregation": req.aggregation,
        "chart_type": req.chart_type or "bar",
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
        "sizes": sizes,
        "series": series,
        "counts": counts,
        "meta": meta,
        "summary": summary,
        "rows_count": len(cats),
    }
