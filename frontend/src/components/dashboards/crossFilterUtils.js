const OP_SYMBOLS = {
    eq: "=",
    neq: "≠",
    gt: ">",
    gte: "≥",
    lt: "<",
    lte: "≤",
    contains: "zawiera",
    in: "∈",
};

/**
 * Wyciąga filtr pojedynczego kliknięcia z wykresu Plotly (obsługuje słupki pionowe/poziome, linie, punkty i wykres kołowy).
 */
export function extractClickFilter(tile, eData) {
    const pt = eData?.points?.[0];
    if (!pt || !tile || tile.type !== "chart") return null;

    const cfg = tile.config || {};
    const chartType = (cfg.chartType || "bar").toLowerCase();
    const xCol = cfg.xAxis || "region";
    const isHorizBar = chartType === "bar" && cfg.orientation === "horizontal";

    let rawVal;
    if (chartType === "pie") {
        rawVal = pt.label;
    } else if (isHorizBar) {
        rawVal = pt.y;
    } else {
        rawVal = pt.x;
    }

    if (rawVal === undefined || rawVal === null || rawVal === "") {
        return null;
    }

    return {
        id: `cf_${tile.id}_eq`,
        column: xCol,
        operator: "eq",
        value: rawVal,
        sourceTileId: tile.id,
        sourceTitle: tile.title || xCol,
        fileId: tile.file_id || null,
    };
}

/**
 * Wyciąga filtry zaznaczenia obszarowego (Box Select / Lasso Select).
 * Dla wykresu scatter tworzy zakresy liczbowe [gte, lte], a dla kategorycznych listę `in`.
 */
export function extractSelectionFilters(tile, eData) {
    const pts = eData?.points || [];
    if (!tile || tile.type !== "chart" || pts.length === 0) return [];

    const cfg = tile.config || {};
    const chartType = (cfg.chartType || "bar").toLowerCase();
    const xCol = cfg.xAxis || "region";
    const yCol = cfg.yAxis || "sprzedaz_pln";
    const isHorizBar = chartType === "bar" && cfg.orientation === "horizontal";
    const baseMeta = {
        sourceTileId: tile.id,
        sourceTitle: tile.title || xCol,
        fileId: tile.file_id || null,
    };

    if (chartType === "scatter") {
        const xs = pts.map((p) => Number(p.x)).filter(Number.isFinite);
        const ys = pts.map((p) => Number(p.y)).filter(Number.isFinite);
        if (!xs.length || !ys.length) return [];

        const minX = Math.round(Math.min(...xs) * 100) / 100;
        const maxX = Math.round(Math.max(...xs) * 100) / 100;
        const minY = Math.round(Math.min(...ys) * 100) / 100;
        const maxY = Math.round(Math.max(...ys) * 100) / 100;

        return [
            {
                id: `cf_${tile.id}_xmin`,
                column: xCol,
                operator: "gte",
                value: minX,
                ...baseMeta,
            },
            {
                id: `cf_${tile.id}_xmax`,
                column: xCol,
                operator: "lte",
                value: maxX,
                ...baseMeta,
            },
            {
                id: `cf_${tile.id}_ymin`,
                column: yCol,
                operator: "gte",
                value: minY,
                ...baseMeta,
            },
            {
                id: `cf_${tile.id}_ymax`,
                column: yCol,
                operator: "lte",
                value: maxY,
                ...baseMeta,
            },
        ];
    }

    const categories = [
        ...new Set(
            pts
                .map((p) => (isHorizBar ? p.y : p.x))
                .filter((v) => v !== undefined && v !== null)
        ),
    ];
    if (categories.length === 0) return [];

    return [
        {
            id: `cf_${tile.id}_in`,
            column: xCol,
            operator: "in",
            value: categories,
            ...baseMeta,
        },
    ];
}

/**
 * Przełącza filtr kliknięcia z danego kafelka (ponowne kliknięcie tej samej wartości wyłącza filtr).
 */
export function toggleTileCrossFilter(existingFilters = [], nextFilter) {
    if (!nextFilter) return existingFilters;

    const isSameActive = existingFilters.some(
        (f) =>
            f.sourceTileId === nextFilter.sourceTileId &&
            f.operator === "eq" &&
            f.column === nextFilter.column &&
            String(f.value) === String(nextFilter.value)
    );

    const withoutSource = existingFilters.filter(
        (f) => f.sourceTileId !== nextFilter.sourceTileId
    );

    return isSameActive ? withoutSource : [...withoutSource, nextFilter];
}

/**
 * Podmienia filtry zaznaczenia lasso/box dla wskazanego kafelka źródłowego.
 */
export function replaceTileSelectionFilters(
    existingFilters = [],
    sourceTileId,
    newFilters = []
) {
    const withoutSource = existingFilters.filter(
        (f) => f.sourceTileId !== sourceTileId
    );
    return [...withoutSource, ...newFilters];
}

/**
 * Zwraca filtry obowiązujące dla danego kafelka:
 * - dopasowane po `file_id` (lub oba w trybie demo `null`),
 * - z pominięciem cross-filtrów wyemitowanych przez ten sam kafelek (`sourceTileId === tile.id`).
 */
export function getEffectiveTileFilters(tile, globalFilters = []) {
    const tileFile = tile?.file_id || null;
    return (globalFilters || []).filter((f) => {
        if (!f || !f.column) return false;
        if (f.sourceTileId && f.sourceTileId === tile.id) {
            return false;
        }
        const filterFile = f.fileId ?? null;
        if (filterFile && tileFile && filterFile !== tileFile) {
            return false;
        }
        return true;
    });
}

/**
 * Podświetla wybrane słupki/wycinki/punkty na kafelku będącym źródłem aktywnego cross-filtru.
 */
export function applySourceHighlightToTraces(
    traces = [],
    tile,
    globalFilters = []
) {
    const ownFilters = (globalFilters || []).filter(
        (f) => f.sourceTileId && f.sourceTileId === tile.id
    );
    if (ownFilters.length === 0 || !traces.length) return traces;

    const eqOrIn = ownFilters.find(
        (f) => f.operator === "eq" || f.operator === "in"
    );
    if (!eqOrIn) return traces;

    const selectedSet = new Set(
        Array.isArray(eqOrIn.value)
            ? eqOrIn.value.map(String)
            : [String(eqOrIn.value)]
    );

    const cfg = tile.config || {};
    const chartType = (cfg.chartType || "bar").toLowerCase();
    const isHorizBar = chartType === "bar" && cfg.orientation === "horizontal";

    return traces.map((trace) => {
        if (trace.type === "pie") {
            const pull = (trace.labels || []).map((l) =>
                selectedSet.has(String(l)) ? 0.08 : 0
            );
            return { ...trace, pull };
        }

        const cats = isHorizBar ? trace.y : trace.x;
        if (!Array.isArray(cats)) return trace;

        const opacities = cats.map((c) =>
            selectedSet.has(String(c)) ? 1.0 : 0.28
        );

        return {
            ...trace,
            marker: {
                ...(trace.marker || {}),
                opacity: opacities,
            },
        };
    });
}

/**
 * Ewaluacja filtrów w pamięci dla trybu demonstracyjnego (bez pliku CSV na backendzie).
 */
export function matchesDemoRow(row, filters = []) {
    return (filters || []).every((f) => {
        if (!f || !f.column) return true;
        const raw = row[f.column];
        const op = (f.operator || "eq").toLowerCase();
        const val = f.value;

        if (op === "eq") return String(raw) === String(val);
        if (op === "neq") return String(raw) !== String(val);
        if (op === "contains") {
            return String(raw ?? "")
                .toLowerCase()
                .includes(String(val ?? "").toLowerCase());
        }
        if (op === "in") {
            const list = Array.isArray(val) ? val.map(String) : [String(val)];
            return list.includes(String(raw));
        }
        const numRow = Number(raw);
        const numVal = Number(val);
        if (!Number.isFinite(numRow) || !Number.isFinite(numVal)) return false;
        if (op === "gt") return numRow > numVal;
        if (op === "gte") return numRow >= numVal;
        if (op === "lt") return numRow < numVal;
        if (op === "lte") return numRow <= numVal;
        return true;
    });
}

export function formatFilterChipLabel(filter) {
    const sym = OP_SYMBOLS[filter.operator] || filter.operator;
    if (Array.isArray(filter.value)) {
        const preview = filter.value.slice(0, 3).join(", ");
        const suffix =
            filter.value.length > 3 ? ` (+${filter.value.length - 3})` : "";
        return `${filter.column} ${sym} [${preview}${suffix}]`;
    }
    return `${filter.column} ${sym} ${filter.value}`;
}