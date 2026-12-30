import base64

import numpy as np

AGGREGATION_CSV = (
    "region,sprzedaz\n"
    "Północ,100\n"
    "Południe,200\n"
    "Północ,150\n"
    "Wschód,50\n"
    "Południe,300\n"
    "Wschód,70\n"
    "Zachód,400\n"
    ",500\n"
).encode()


def _timeseries_csv(n: int = 6000) -> bytes:
    rng = np.random.default_rng(0)
    rows = "".join(f"2024-01-01 {i:04d},{v}\n" for i, v in enumerate(rng.normal(0, 10, n)))
    return ("timestamp,wartosc\n" + rows).encode("utf-8")


def test_bar_chart_returns_image_code_and_summary(client, upload):
    upload(AGGREGATION_CSV, "agg.csv")
    res = client.post(
        "/plot/bar",
        json={
            "file_id": "agg.csv",
            "x_col": "region",
            "y_col": "sprzedaz",
            "sort_order": "desc",
            "filters": [{"column": "sprzedaz", "operator": "gt", "value": 60}],
        },
    )
    body = res.json()

    assert res.status_code == 200
    assert body["status"] == "success"
    assert len(body["image"]) > 100
    assert "pl.scan_parquet" in body["code"]
    # Wiersz bez regionu odpada przy grupowaniu, Wschód zostaje dzięki wartości 70
    assert body["summary"]["categories_count"] == 4


def test_bar_chart_orders_numeric_x_and_counts_rows(client, upload):
    upload(b"rok,cena\n2019,10\n2001,20\n2020,30\n2019,30\n2010,\n", "lata.csv")
    body = {"file_id": "lata.csv", "x_col": "rok", "y_col": "cena", "aggregation": "mean"}

    default = client.post("/plot/bar", json=body).json()
    by_value = client.post("/plot/bar", json={**body, "sort_order": "desc"}).json()

    # Rok 2010 nie ma ceny, więc nie ma też słupka
    assert default["data"] == {
        "x": ["2001", "2019", "2020"],
        "y": [20.0, 20.0, 30.0],
        "rows": [1, 2, 1],
    }
    assert "grouped.sort(by='rok', descending=False)" in default["code"]
    assert by_value["data"]["x"][0] == "2020"


def test_bar_chart_legacy_get(client, upload):
    upload(AGGREGATION_CSV, "agg.csv")
    res = client.get(
        "/plot/bar", params={"file_id": "agg.csv", "x_col": "region", "y_col": "sprzedaz"}
    )

    assert res.json()["status"] == "success"


def test_line_chart_returns_image(client, upload):
    upload(AGGREGATION_CSV, "agg.csv")
    res = client.get(
        "/plot/line", params={"file_id": "agg.csv", "x_col": "region", "y_col": "sprzedaz"}
    )

    assert len(res.json()["image"]) > 100


def test_chart_data_with_filters(client, upload):
    upload(AGGREGATION_CSV, "agg.csv")
    body = client.post(
        "/api/chart/data",
        json={
            "file_id": "agg.csv",
            "x_col": "region",
            "y_col": "sprzedaz",
            "sort_order": "desc",
            "filters": [{"column": "region", "operator": "in", "value": ["Południe", "Zachód"]}],
        },
    ).json()

    assert body["status"] == "success"
    assert body["x"] == ["Południe", "Zachód"]
    assert body["y"] == [500.0, 400.0]
    meta = body["meta"]
    assert meta["file_id"] == "agg.csv"
    assert meta["chart_type"] == "bar"
    assert meta["filters_applied"] == 1
    assert meta["returned_rows"] == 2
    assert meta["execution_time_ms"] >= 0
    assert body["summary"]["total_sum"] == 900.0


def test_chart_data_auto_downsamples_only_line_series(client, upload):
    upload(_timeseries_csv(), "ts.csv")
    base = {"file_id": "ts.csv", "x_col": "timestamp", "y_col": "wartosc", "aggregation": "none"}

    line = client.post("/api/chart/data", json={**base, "chart_type": "line"}).json()
    assert len(line["x"]) == 1000
    assert line["meta"]["downsampling"]["downsampled"] is True
    assert line["meta"]["downsampling"]["original_points"] == 6000

    bar = client.post("/api/chart/data", json={**base, "chart_type": "bar"}).json()
    assert len(bar["x"]) == 6000
    assert bar["meta"]["downsampling"]["downsampled"] is False


def test_chart_data_downsampling_can_be_forced_or_disabled(client, upload):
    upload(_timeseries_csv(), "ts.csv")
    base = {
        "file_id": "ts.csv",
        "x_col": "timestamp",
        "y_col": "wartosc",
        "aggregation": "none",
        "chart_type": "line",
    }

    disabled = client.post("/api/chart/data", json={**base, "downsample": False}).json()
    assert len(disabled["x"]) == 6000

    forced = client.post(
        "/api/chart/data", json={**base, "downsample": True, "downsample_threshold": 350}
    ).json()
    assert len(forced["x"]) == 350
    assert forced["meta"]["downsampling"]["downsampled"] is True


def test_unknown_file_returns_404(client):
    responses = [
        client.post("/plot/bar", json={"file_id": "brak.csv", "x_col": "a", "y_col": "b"}),
        client.get("/plot/line", params={"file_id": "brak.csv", "x_col": "a", "y_col": "b"}),
        client.post("/api/chart/data", json={"file_id": "brak.csv", "x_col": "a", "y_col": "b"}),
        client.post("/api/chart/render", json={"file_id": "brak.csv", "x_col": "a", "y_col": "b"}),
        client.post("/api/chart/suggest", json={"file_id": "brak.csv", "columns": ["a"]}),
    ]

    for res in responses:
        assert res.status_code == 404
        assert "brak.csv" in res.json()["detail"]


def test_unknown_column_returns_422(client, upload):
    upload(AGGREGATION_CSV, "agg.csv")
    res = client.post(
        "/api/chart/data", json={"file_id": "agg.csv", "x_col": "nie_ma", "y_col": "sprzedaz"}
    )

    assert res.status_code == 422
    assert "nie_ma" in res.json()["detail"]


def test_chart_suggest_endpoint_returns_recommendations(client, upload):
    upload(AGGREGATION_CSV, "agg.csv")
    res = client.post(
        "/api/chart/suggest",
        json={"file_id": "agg.csv", "columns": ["region", "sprzedaz"]},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "success"
    assert body["chart_type"] == "bar"
    assert body["default_aggregation"] == "sum"
    assert body["suggested_x"] == "region"
    assert body["suggested_y"] == "sprzedaz"
    assert len(body["recommendations"]) >= 2
    assert body["recommendations"][0]["chart_type"] == "bar"


def test_chart_suggest_unknown_column_returns_422(client, upload):
    upload(AGGREGATION_CSV, "agg.csv")
    res = client.post(
        "/api/chart/suggest",
        json={"file_id": "agg.csv", "columns": ["nieznana_kolumna"]},
    )
    assert res.status_code == 422
    assert "nieznana_kolumna" in res.json()["detail"]


GROUPED_CSV = (
    "region,kategoria,sprzedaz,ilosc\n"
    "Północ,Elektronika,100,5\n"
    "Północ,Moda,80,10\n"
    "Południe,Elektronika,250,12\n"
    "Południe,Moda,120,15\n"
    "Północ,Elektronika,50,3\n"
).encode()


def test_chart_data_grouped_multi_series(client, upload):
    upload(GROUPED_CSV, "grouped.csv")
    res = client.post(
        "/api/chart/data",
        json={
            "file_id": "grouped.csv",
            "x_col": "region",
            "y_col": "sprzedaz",
            "group_col": "kategoria",
            "aggregation": "sum",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["meta"]["group_col"] == "kategoria"
    assert body["meta"]["series_count"] == 2
    assert len(body["series"]) == 2

    by_name = {s["name"]: dict(zip(s["x"], s["y"], strict=True)) for s in body["series"]}
    assert by_name["Elektronika"]["Północ"] == 150.0
    assert by_name["Elektronika"]["Południe"] == 250.0
    assert by_name["Moda"]["Północ"] == 80.0


def test_chart_data_scatter_with_group_and_size(client, upload):
    upload(GROUPED_CSV, "grouped.csv")
    res = client.post(
        "/api/chart/data",
        json={
            "file_id": "grouped.csv",
            "x_col": "sprzedaz",
            "y_col": "ilosc",
            "group_col": "kategoria",
            "size_col": "ilosc",
            "aggregation": "raw",
            "chart_type": "scatter",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["sizes"] is not None
    assert len(body["sizes"]) == 5
    assert len(body["series"]) == 2
    assert body["series"][0]["sizes"] is not None


def test_chart_data_unknown_group_or_size_column_returns_422(client, upload):
    upload(GROUPED_CSV, "grouped.csv")
    res_group = client.post(
        "/api/chart/data",
        json={
            "file_id": "grouped.csv",
            "x_col": "region",
            "y_col": "sprzedaz",
            "group_col": "brak_grupy",
        },
    )
    assert res_group.status_code == 422

    res_size = client.post(
        "/api/chart/data",
        json={
            "file_id": "grouped.csv",
            "x_col": "region",
            "y_col": "sprzedaz",
            "size_col": "brak_rozmiaru",
        },
    )
    assert res_size.status_code == 422


def test_generated_plotly_code_executes_in_sandbox(client, upload):
    upload(GROUPED_CSV, "grouped.csv")
    code_res = client.post(
        "/api/chart/code",
        json={
            "file_id": "grouped.csv",
            "chart_type": "bar",
            "x_col": "region",
            "y_col": "sprzedaz",
            "group_col": "kategoria",
            "size_col": "ilosc",
            "aggregation": "sum",
            "theme": "dark",
            "filters": [{"column": "sprzedaz", "operator": "gt", "value": 40}],
        },
    )
    assert code_res.status_code == 200
    generated_code = code_res.json()["code"]
    assert "import plotly.graph_objects as go" in generated_code

    sandbox_res = client.post(
        "/api/sandbox/run",
        json={
            "file_id": "grouped.csv",
            "code": generated_code,
        },
    )
    assert sandbox_res.status_code == 200
    sb_body = sandbox_res.json()
    assert sb_body["exit_code"] == 0, sb_body["stderr"]
    assert sb_body["chart_data"] is not None
    assert len(sb_body["chart_data"]["data"]) == 2


def test_chart_data_true_2d_heatmap_pivot_and_crosstab(client, upload):
    upload(GROUPED_CSV, "grouped.csv")

    # 1. Pivot 3-kolumnowy: region x kategoria -> SUMA(sprzedaz)
    pivot_res = client.post(
        "/api/chart/data",
        json={
            "file_id": "grouped.csv",
            "chart_type": "heatmap",
            "x_col": "region",
            "y_col": "sprzedaz",
            "group_col": "kategoria",
            "aggregation": "sum",
        },
    )
    assert pivot_res.status_code == 200
    hm = pivot_res.json()["heatmap"]
    assert hm is not None
    assert set(hm["x"]) == {"Północ", "Południe"}
    assert set(hm["y"]) == {"Elektronika", "Moda"}
    assert len(hm["z"]) == 2
    assert len(hm["z"][0]) == 2
    xi = hm["x"].index("Północ")
    yi = hm["y"].index("Elektronika")
    assert hm["z"][yi][xi] == 150.0

    # 2. Tabela krzyżowa 2-kolumnowa: region x kategoria -> Liczność
    ct_res = client.post(
        "/api/chart/data",
        json={
            "file_id": "grouped.csv",
            "chart_type": "heatmap",
            "x_col": "region",
            "y_col": "kategoria",
        },
    )
    assert ct_res.status_code == 200
    hm_ct = ct_res.json()["heatmap"]
    xi_ct = hm_ct["x"].index("Północ")
    yi_ct = hm_ct["y"].index("Elektronika")
    assert hm_ct["z"][yi_ct][xi_ct] == 2.0


def test_chart_data_box_plot_and_sandbox_code_execution(client, upload):
    upload(GROUPED_CSV, "grouped.csv")
    box_res = client.post(
        "/api/chart/data",
        json={
            "file_id": "grouped.csv",
            "chart_type": "box",
            "x_col": "region",
            "y_col": "sprzedaz",
            "group_col": "kategoria",
        },
    )
    assert box_res.status_code == 200
    body = box_res.json()
    assert body["meta"]["chart_type"] == "box"
    assert body["meta"]["aggregation"] == "raw"
    assert len(body["series"]) == 2

    code_res = client.post(
        "/api/chart/code",
        json={
            "file_id": "grouped.csv",
            "chart_type": "heatmap",
            "x_col": "region",
            "y_col": "sprzedaz",
            "group_col": "kategoria",
            "aggregation": "sum",
        },
    )
    assert code_res.status_code == 200
    sb_res = client.post(
        "/api/sandbox/run",
        json={"file_id": "grouped.csv", "code": code_res.json()["code"]},
    )
    assert sb_res.status_code == 200
    assert sb_res.json()["exit_code"] == 0, sb_res.json()["stderr"]
    assert sb_res.json()["chart_data"]["data"][0]["type"] == "heatmap"


def test_unified_chart_render_endpoint_all_chart_types(client, upload):
    upload(GROUPED_CSV, "grouped.csv")
    configs = [
        {
            "chart_type": "bar",
            "x_col": "region",
            "y_col": "sprzedaz",
            "group_col": "kategoria",
            "show_values": True,
        },
        {
            "chart_type": "line",
            "x_col": "region",
            "y_col": "sprzedaz",
            "theme": "dark",
        },
        {
            "chart_type": "scatter",
            "x_col": "sprzedaz",
            "y_col": "ilosc",
            "group_col": "kategoria",
            "size_col": "ilosc",
        },
        {
            "chart_type": "pie",
            "x_col": "region",
            "y_col": "sprzedaz",
            "palette": "viridis",
        },
        {
            "chart_type": "heatmap",
            "x_col": "region",
            "y_col": "sprzedaz",
            "group_col": "kategoria",
            "show_values": True,
        },
        {
            "chart_type": "box",
            "x_col": "region",
            "y_col": "sprzedaz",
            "group_col": "kategoria",
        },
    ]

    for cfg in configs:
        res = client.post("/api/chart/render", json={"file_id": "grouped.csv", **cfg})
        assert res.status_code == 200, f"Render failed for {cfg['chart_type']}: {res.text}"
        body = res.json()
        assert body["status"] == "success"
        raw_png = base64.b64decode(body["image"])
        assert raw_png.startswith(b"\x89PNG\r\n\x1a\n")
        assert "import plotly.graph_objects as go" in body["code"]
        assert body["meta"]["chart_type"] == cfg["chart_type"]


def test_unified_chart_render_rejects_unsupported_type_and_unknown_column(client, upload):
    upload(GROUPED_CSV, "grouped.csv")

    bad_type = client.post(
        "/api/chart/render",
        json={
            "file_id": "grouped.csv",
            "chart_type": "radar_3d",
            "x_col": "region",
            "y_col": "sprzedaz",
        },
    )
    assert bad_type.status_code == 422

    bad_col = client.post(
        "/api/chart/render",
        json={
            "file_id": "grouped.csv",
            "chart_type": "pie",
            "x_col": "nie_istnieje",
            "y_col": "sprzedaz",
        },
    )
    assert bad_col.status_code == 422


def test_line_chart_sorts_numeric_x_ascending_by_default(client, upload):
    unsorted_numeric = b"krok,wartosc\n10,100\n2,20\n100,1000\n1,10\n"
    upload(unsorted_numeric, "num_line.csv")

    data_res = client.post(
        "/api/chart/data",
        json={
            "file_id": "num_line.csv",
            "chart_type": "line",
            "x_col": "krok",
            "y_col": "wartosc",
            "aggregation": "sum",
            "sort_order": "none",
        },
    )
    assert data_res.status_code == 200
    assert data_res.json()["x"] == [1, 2, 10, 100]
    assert data_res.json()["y"] == [10.0, 20.0, 100.0, 1000.0]

    render_res = client.post(
        "/api/chart/render",
        json={
            "file_id": "num_line.csv",
            "chart_type": "line",
            "x_col": "krok",
            "y_col": "wartosc",
            "aggregation": "sum",
            "sort_order": "none",
        },
    )
    assert render_res.status_code == 200
    assert base64.b64decode(render_res.json()["image"]).startswith(b"\x89PNG\r\n\x1a\n")
