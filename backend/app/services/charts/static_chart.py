import polars as pl

from app.schemas.charts import ChartCodeRequest, ChartDataRequest, ChartRenderRequest
from app.services.charts.chart_data import build_chart_data
from app.services.charts.code_generation import generate_plotly_code_polars
from app.services.charts.rendering import render_unified_chart_png


def build_static_chart_with_payload(lf: pl.LazyFrame, req: ChartRenderRequest) -> tuple[dict, dict]:
    """
    Buduje ujednolicony wykres statyczny PNG (Matplotlib) oraz zwraca też surowy payload
    agregacji (używany m.in. przez generator raportów PDF i zestawienia faktów dla AI).
    """
    chart_type = (req.chart_type or "bar").lower()
    effective_agg = "raw" if chart_type in ("scatter", "box") else req.aggregation

    data_req = ChartDataRequest(
        file_id=req.file_id,
        x_col=req.x_col,
        y_col=req.y_col,
        group_col=req.group_col,
        size_col=req.size_col,
        aggregation=effective_agg,
        sort_order=req.sort_order,
        limit=req.limit,
        chart_type=chart_type,
        filters=req.filters,
        downsample=req.downsample,
        downsample_threshold=req.downsample_threshold,
    )
    payload = build_chart_data(lf, data_req)
    image_b64 = render_unified_chart_png(payload, req)

    code_req = ChartCodeRequest(
        file_id=req.file_id,
        chart_type=chart_type,
        x_col=req.x_col,
        y_col=req.y_col,
        group_col=req.group_col,
        size_col=req.size_col,
        aggregation=req.aggregation,
        sort_order=req.sort_order,
        limit=req.limit,
        orientation=req.orientation,
        color=req.color,
        palette=req.palette,
        theme=req.theme,
        title=req.title,
        x_label=req.x_label,
        y_label=req.y_label,
        rotation=req.rotation,
        show_grid=req.show_grid,
        show_values=req.show_values,
        filters=req.filters,
    )

    result = {
        "image": image_b64,
        "code": generate_plotly_code_polars(code_req),
        "summary": payload["summary"],
        "meta": payload["meta"],
    }
    return result, payload


def build_static_chart(lf: pl.LazyFrame, req: ChartRenderRequest) -> dict:
    """
    Buduje ujednolicony wykres statyczny PNG (Matplotlib) dla dowolnego typu wykresu,
    korzystając z tego samego potoku agregacji/downsamplingu Polars co widok Plotly.js.
    """
    result, _ = build_static_chart_with_payload(lf, req)
    return result
