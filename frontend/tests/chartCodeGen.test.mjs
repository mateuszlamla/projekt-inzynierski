import assert from "node:assert/strict";
import { test } from "node:test";

import { generatePolarsPlotlyCode } from "../src/components/charts/chartCodeGen.js";

test("generuje kod Polars + Plotly dla wykresu grupowanego z filtrami", () => {
    const code = generatePolarsPlotlyCode(
        {
            chartType: "bar",
            xAxis: "region",
            yAxis: "sprzedaz_pln",
            groupCol: "kategoria",
            aggregation: "sum",
            sortOrder: "desc",
            theme: "dark",
            filters: [{ column: "sprzedaz_pln", operator: "gt", value: 1000 }],
        },
        { fileId: "dane.csv", fileName: "dane.csv" }
    );

    assert.match(code, /import polars as pl/);
    assert.match(code, /import plotly\.graph_objects as go/);
    assert.match(code, /lf\.filter\(pl\.col\("sprzedaz_pln"\) > 1000\)/);
    assert.match(code, /lf\.group_by\(\["region", "kategoria"\]\)/);
    assert.match(code, /barmode='group'/);
    assert.match(code, /paper_bgcolor="#0f172a"/);
});

test("generuje kod scatter z skalowaniem rozmiaru oraz tryb demo bez pliku", () => {
    const code = generatePolarsPlotlyCode({
        chartType: "scatter",
        xAxis: "sprzedaz_pln",
        yAxis: "marza_procent",
        sizeCol: "ilosc_sztuk",
    });

    assert.match(code, /df = pl\.DataFrame\(/);
    assert.match(code, /def _scale_sizes\(/);
    assert.match(code, /go\.Scatter\(/);
});

test("generuje macierz 2D go.Heatmap oraz wykres pudełkowy go.Box", () => {
    const hmCode = generatePolarsPlotlyCode({
        chartType: "heatmap",
        xAxis: "region",
        yAxis: "sprzedaz_pln",
        groupCol: "kategoria",
        aggregation: "mean",
    });
    assert.match(hmCode, /z_matrix = \[/);
    assert.match(hmCode, /go\.Heatmap\(/);

    const boxCode = generatePolarsPlotlyCode({
        chartType: "box",
        xAxis: "region",
        yAxis: "sprzedaz_pln",
        groupCol: "kategoria",
    });
    assert.match(boxCode, /go\.Box\(/);
    assert.match(boxCode, /boxmode='group'/);
});