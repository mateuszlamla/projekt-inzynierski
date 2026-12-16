import base64

import matplotlib.pyplot as plt

from app.schemas.charts import ChartRenderRequest
from app.services.charts.rendering import _format_value_axis, render_unified_chart_png

NBSP = " "
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def test_value_axis_uses_polish_numbers_without_scientific_offset():
    fig, ax = plt.subplots()
    try:
        ax.bar(["A", "B"], [10_000_000, 45_000_000])
        _format_value_axis(ax.yaxis)
        fig.canvas.draw()

        labels = [label.get_text() for label in ax.get_yticklabels()]
        assert f"40{NBSP}000{NBSP}000" in labels
        # Bez mnożnika „1e7” w rogu osi
        assert ax.yaxis.get_offset_text().get_text() == ""
    finally:
        plt.close(fig)


def test_render_unified_chart_png_supports_all_chart_types_and_themes():
    cases = [
        (
            "bar",
            {
                "x": ["Północ", "Południe"],
                "y": [150.0, 250.0],
                "series": [
                    {"name": "Elektronika", "x": ["Północ", "Południe"], "y": [100.0, 200.0]},
                    {"name": "Moda", "x": ["Północ", "Południe"], "y": [50.0, 50.0]},
                ],
                "meta": {"aggregation": "sum"},
            },
            {"theme": "white", "palette": "viridis", "show_values": True},
        ),
        (
            "line",
            {
                "x": ["2024-01", "2024-02", "2024-03"],
                "y": [10.0, 25.0, 18.0],
                "meta": {"aggregation": "mean"},
            },
            {"theme": "dark", "show_values": True},
        ),
        (
            "scatter",
            {
                "x": [10.0, 20.0, 30.0],
                "y": [5.0, 12.0, 18.0],
                "sizes": [5.0, 15.0, 30.0],
                "meta": {"aggregation": "raw"},
            },
            {"theme": "minimal", "size_col": "ilosc"},
        ),
        (
            "pie",
            {
                "x": ["A", "B", "C"],
                "y": [40.0, 35.0, 25.0],
                "meta": {"aggregation": "sum"},
            },
            {"theme": "dark", "palette": "pastel"},
        ),
        (
            "heatmap",
            {
                "x": ["Północ", "Południe"],
                "y": [150.0, 250.0],
                "heatmap": {
                    "x": ["Północ", "Południe"],
                    "y": ["Elektronika", "Moda"],
                    "z": [[150.0, 250.0], [80.0, 120.0]],
                    "value_label": "SUMA(sprzedaz)",
                },
                "meta": {"group_col": "kategoria", "aggregation": "sum"},
            },
            {"theme": "white", "palette": "plasma", "show_values": True},
        ),
        (
            "box",
            {
                "x": ["Północ", "Północ", "Południe", "Południe"],
                "y": [100.0, 150.0, 200.0, 300.0],
                "meta": {"aggregation": "raw"},
            },
            {"theme": "white", "orientation": "horizontal"},
        ),
    ]

    for chart_type, payload, extra in cases:
        req = ChartRenderRequest(
            file_id="demo.csv",
            chart_type=chart_type,
            x_col="region",
            y_col="sprzedaz",
            **extra,
        )
        b64 = render_unified_chart_png(payload, req)
        raw = base64.b64decode(b64)
        assert raw.startswith(PNG_MAGIC), f"Brak nagłówka PNG dla {chart_type}"
        assert len(raw) > 1000
