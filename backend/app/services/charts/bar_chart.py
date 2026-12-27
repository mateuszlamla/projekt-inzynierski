import polars as pl

from app.exceptions import InvalidRequestError
from app.schemas.charts import BarChartRequest
from app.services.charts.aggregation import (
    AGGREGATION_LABELS,
    SAME_COL_VALUE_ALIAS,
    aggregate_data,
    compute_summary,
)
from app.services.charts.code_generation import generate_bar_code_polars
from app.services.charts.rendering import render_bar_png


def _label(value: str | None, default: str) -> str:
    return value.strip() if value and value.strip() else default


def _sort_order(lf: pl.LazyFrame, req: BarChartRequest) -> str:
    """Bez wybranego sortowania liczby i daty na osi X idą rosnąco, a nie przypadkowo."""
    dtype = lf.collect_schema().get(req.x_col)
    if (
        req.sort_order == "none"
        and dtype is not None
        and (dtype.is_numeric() or dtype.is_temporal())
    ):
        return "alpha"
    return req.sort_order


def _row_counts(lf: pl.LazyFrame, req: BarChartRequest, filters: list[dict] | None) -> dict:
    """Liczba wierszy, z których powstał każdy słupek."""
    counts = aggregate_data(
        lf=lf, x_col=req.x_col, y_col=req.y_col, aggregation="count", filters=filters
    )
    val_col = SAME_COL_VALUE_ALIAS if SAME_COL_VALUE_ALIAS in counts.columns else req.y_col
    return dict(zip(counts[req.x_col].to_list(), counts[val_col].to_list(), strict=True))


def build_bar_chart(lf: pl.LazyFrame, req: BarChartRequest) -> dict:
    """
    Wykres słupkowy jako PNG razem z odpowiadającym mu kodem Polars + Matplotlib
    i podsumowaniem zagregowanych wartości.
    """
    filters = [f.model_dump() for f in req.filters] if req.filters else None
    sort_order = _sort_order(lf, req)
    df_agg = aggregate_data(
        lf=lf,
        x_col=req.x_col,
        y_col=req.y_col,
        aggregation=req.aggregation,
        sort_order=sort_order,
        limit=req.limit,
        filters=filters,
    )
    if len(df_agg) == 0:
        raise InvalidRequestError("Brak danych po agregacji")

    val_col = SAME_COL_VALUE_ALIAS if SAME_COL_VALUE_ALIAS in df_agg.columns else req.y_col
    cats = [str(c) for c in df_agg[req.x_col].to_list()]
    vals = [float(v) if v is not None else 0.0 for v in df_agg[val_col].to_list()]
    row_counts = _row_counts(lf, req, filters)
    agg_name = AGGREGATION_LABELS.get(req.aggregation, "Wartość")

    title = _label(req.title, f"{agg_name} {req.y_col} wg {req.x_col}")
    x_label = _label(req.x_label, req.x_col)
    y_label = _label(req.y_label, f"{agg_name} {req.y_col}")

    return {
        "image": render_bar_png(cats, vals, req, title, x_label, y_label),
        "code": generate_bar_code_polars(
            file_id=req.file_id,
            x_col=req.x_col,
            y_col=req.y_col,
            aggregation=req.aggregation,
            sort_order=sort_order,
            limit=req.limit,
            orientation=req.orientation,
            color=req.color,
            rotation=req.rotation,
            show_grid=req.show_grid,
            title=title,
            x_label=req.x_label,
            y_label=req.y_label,
        ),
        "summary": compute_summary(df_agg, req.y_col),
        # Zagregowane wartości słupków, np. do opisu wykresu przez model językowy w raporcie
        "data": {
            "x": cats,
            "y": vals,
            "rows": [row_counts.get(c, 0) for c in df_agg[req.x_col].to_list()],
        },
    }
