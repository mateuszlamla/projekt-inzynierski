import assert from "node:assert/strict";
import { test } from "node:test";

import {
    extractClickFilter,
    extractSelectionFilters,
    toggleTileCrossFilter,
    getEffectiveTileFilters,
    applySourceHighlightToTraces,
} from "../src/components/dashboards/crossFilterUtils.js";

const barTile = {
    id: "tile_a",
    type: "chart",
    title: "Sprzedaż wg regionu",
    file_id: "sales.csv",
    config: { chartType: "bar", xAxis: "region", yAxis: "sprzedaz" },
};

const siblingTile = {
    id: "tile_b",
    type: "kpi",
    file_id: "sales.csv",
    config: { xAxis: "kategoria", yAxis: "sprzedaz" },
};

const otherFileTile = {
    id: "tile_c",
    type: "chart",
    file_id: "toyota.csv",
    config: { chartType: "bar", xAxis: "model", yAxis: "price" },
};

test("wyciąga i przełącza cross-filter po kliknięciu słupka oraz wycinka kołowego", () => {
    const flt = extractClickFilter(barTile, { points: [{ x: "Południe", y: 500 }] });
    assert.equal(flt.column, "region");
    assert.equal(flt.value, "Południe");
    assert.equal(flt.sourceTileId, "tile_a");

    const active = toggleTileCrossFilter([], flt);
    assert.equal(active.length, 1);

    // Ponowne kliknięcie tego samego słupka wyłącza filtr
    const toggledOff = toggleTileCrossFilter(active, flt);
    assert.equal(toggledOff.length, 0);

    const pieTile = {
        id: "tile_pie",
        type: "chart",
        config: { chartType: "pie", xAxis: "kategoria" },
    };
    const pieFlt = extractClickFilter(pieTile, { points: [{ label: "Elektronika" }] });
    assert.equal(pieFlt.value, "Elektronika");
});

test("filtruje wyłącznie sąsiednie kafelki z tego samego zbioru, a źródło podświetla", () => {
    const flt = extractClickFilter(barTile, { points: [{ x: "Południe" }] });
    const globalFilters = [flt];

    // Źródło nie filtruje samego siebie, ale sąsiedni kafelek z sales.csv dostaje filtr
    assert.equal(getEffectiveTileFilters(barTile, globalFilters).length, 0);
    assert.equal(getEffectiveTileFilters(siblingTile, globalFilters).length, 1);
    // Kafelek z innego pliku CSV (toyota.csv) jest izolowany
    assert.equal(getEffectiveTileFilters(otherFileTile, globalFilters).length, 0);

    const highlighted = applySourceHighlightToTraces(
        [{ type: "bar", x: ["Północ", "Południe"], y: [250, 500], marker: {} }],
        barTile,
        globalFilters
    );
    assert.deepEqual(highlighted[0].marker.opacity, [0.28, 1.0]);
});

test("tworzy zakresy liczbowe dla zaznaczenia box/lasso na wykresie scatter", () => {
    const scatterTile = {
        id: "tile_sc",
        type: "chart",
        file_id: "toyota.csv",
        config: { chartType: "scatter", xAxis: "mileage", yAxis: "price" },
    };
    const rangeFilters = extractSelectionFilters(scatterTile, {
        points: [
            { x: 10000, y: 15000 },
            { x: 25000, y: 22000 },
        ],
    });
    assert.equal(rangeFilters.length, 4);
    assert.equal(rangeFilters[0].operator, "gte");
    assert.equal(rangeFilters[1].value, 25000);
});