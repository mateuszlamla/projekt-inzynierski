import assert from "node:assert/strict";
import { test } from "node:test";

import {
    buildChartSpecObject,
    serializeChartSpec,
    parseChartSpecJson,
} from "../src/components/charts/chartSpec.js";

test("serializuje i parsuje specyfikację wykresu w obie strony", () => {
    const json = serializeChartSpec(
        {
            chartType: "bar",
            aggregation: "mean",
            sortOrder: "desc",
            limit: "10",
            theme: "dark",
            palette: "vibrant",
            colorHex: "#3b82f6",
            title: "Średnia sprzedaż",
            showGrid: false,
            showValues: true,
            rotation: 30,
            orientation: "horizontal",
            layoutOverrides: { yaxis: { type: "log" } },
        },
        {
            effX: "region",
            effY: "sprzedaz_pln",
            effColor: "kategoria",
            effSize: "ilosc_sztuk",
        }
    );

    const res = parseChartSpecJson(json);
    assert.equal(res.ok, true);
    assert.equal(res.patch.chartType, "bar");
    assert.equal(res.patch.xAxis, "region");
    assert.equal(res.patch.yAxis, "sprzedaz_pln");
    assert.equal(res.patch.color, "kategoria");
    assert.equal(res.patch.size, "ilosc_sztuk");
    assert.equal(res.patch.aggregation, "mean");
    assert.equal(res.patch.limit, "10");
    assert.equal(res.patch.theme, "dark");
    assert.equal(res.patch.showGrid, false);
    assert.equal(res.patch.showValues, true);
    assert.deepEqual(res.patch.layoutOverrides, { yaxis: { type: "log" } });
});

test("odrzuca niepoprawny JSON oraz niedozwolone wartości wyliczeniowe", () => {
    const badSyntax = parseChartSpecJson("{ chartType: ");
    assert.equal(badSyntax.ok, false);
    assert.match(badSyntax.error, /JSON/);

    const badType = parseChartSpecJson(JSON.stringify({ chartType: "radar" }));
    assert.equal(badType.ok, false);
    assert.match(badType.error, /chartType/);

    const badHex = parseChartSpecJson(JSON.stringify({ colorHex: "red" }));
    assert.equal(badHex.ok, false);
    assert.match(badHex.error, /colorHex/);
});

test("normalizuje limit numeryczny i tekstowy do formatu magazynu Zustand", () => {
    const numLimit = parseChartSpecJson(JSON.stringify({ limit: 5 }));
    assert.equal(numLimit.ok, true);
    assert.equal(numLimit.patch.limit, "5");

    const allLimit = parseChartSpecJson(JSON.stringify({ limit: "all" }));
    assert.equal(allLimit.ok, true);
    assert.equal(allLimit.patch.limit, "all");

    const specObj = buildChartSpecObject({ limit: "20" });
    assert.equal(specObj.limit, 20);
});