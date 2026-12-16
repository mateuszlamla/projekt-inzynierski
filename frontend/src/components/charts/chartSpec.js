export const VALID_CHART_TYPES = ["bar", "line", "scatter", "pie", "heatmap", "box"];
export const VALID_AGGREGATIONS = [
    "sum",
    "mean",
    "count",
    "min",
    "max",
    "median",
];
export const VALID_SORT_ORDERS = ["none", "desc", "asc", "alpha"];
export const VALID_ORIENTATIONS = ["vertical", "horizontal"];
export const VALID_THEMES = ["white", "dark", "minimal"];
export const VALID_PALETTES = ["custom", "vibrant", "pastel", "coolwarm"];

function isPlainObject(val) {
    return Boolean(val) && typeof val === "object" && !Array.isArray(val);
}

/**
 * Tworzy kanoniczny obiekt specyfikacji wykresu na podstawie stanu GUI.
 */
export function buildChartSpecObject(
    state,
    { effX = "", effY = "", effColor = "", effSize = "" } = {}
) {
    const parsedLimit =
        state.limit === "all" || state.limit === null || state.limit === undefined
            ? "all"
            : Number(state.limit) || "all";

    return {
        chartType: state.chartType || "bar",
        xAxis: effX || state.xAxis || "",
        yAxis: effY || state.yAxis || "",
        groupCol: effColor || state.color || "",
        sizeCol: effSize || state.size || "",
        aggregation: state.aggregation || "sum",
        sortOrder: state.sortOrder || "none",
        limit: parsedLimit,
        orientation: state.orientation || "vertical",
        theme: state.theme || "white",
        palette: state.palette || "custom",
        colorHex: state.colorHex || "#a855f7",
        title: state.title || "",
        xLabel: state.xLabel || "",
        yLabel: state.yLabel || "",
        rotation: Number(state.rotation ?? 45),
        showGrid: state.showGrid !== false,
        showValues: Boolean(state.showValues),
        filters: Array.isArray(state.filters) ? state.filters : [],
        layoutOverrides: isPlainObject(state.layoutOverrides)
            ? state.layoutOverrides
            : {},
    };
}

export function serializeChartSpec(state, effectiveAxes) {
    return JSON.stringify(buildChartSpecObject(state, effectiveAxes), null, 2);
}

/**
 * Parsuje i waliduje tekst JSON z edytora Monaco do łatki (patch) dla useChartStore.
 */
export function parseChartSpecJson(jsonText) {
    let parsed;
    try {
        parsed = JSON.parse(jsonText);
    } catch (err) {
        return {
            ok: false,
            error: `Błąd składni JSON: ${err.message}`,
        };
    }

    if (!isPlainObject(parsed)) {
        return {
            ok: false,
            error: "Specyfikacja wykresu musi być obiektem JSON.",
        };
    }

    const patch = {};

    if (parsed.chartType !== undefined) {
        if (!VALID_CHART_TYPES.includes(parsed.chartType)) {
            return {
                ok: false,
                error: `Nieznany chartType "${parsed.chartType}". Dozwolone: ${VALID_CHART_TYPES.join(", ")}.`,
            };
        }
        patch.chartType = parsed.chartType;
    }

    if (parsed.xAxis !== undefined) {
        if (typeof parsed.xAxis !== "string") {
            return { ok: false, error: 'Pole "xAxis" musi być tekstem.' };
        }
        patch.xAxis = parsed.xAxis;
    }

    if (parsed.yAxis !== undefined) {
        if (typeof parsed.yAxis !== "string") {
            return { ok: false, error: 'Pole "yAxis" musi być tekstem.' };
        }
        patch.yAxis = parsed.yAxis;
    }

    if (parsed.groupCol !== undefined) {
        if (typeof parsed.groupCol !== "string" && parsed.groupCol !== null) {
            return { ok: false, error: 'Pole "groupCol" musi być tekstem lub null.' };
        }
        patch.color = parsed.groupCol || "";
    }

    if (parsed.sizeCol !== undefined) {
        if (typeof parsed.sizeCol !== "string" && parsed.sizeCol !== null) {
            return { ok: false, error: 'Pole "sizeCol" musi być tekstem lub null.' };
        }
        patch.size = parsed.sizeCol || "";
    }

    if (parsed.aggregation !== undefined) {
        if (!VALID_AGGREGATIONS.includes(parsed.aggregation)) {
            return {
                ok: false,
                error: `Nieznana agregacja "${parsed.aggregation}". Dozwolone: ${VALID_AGGREGATIONS.join(", ")}.`,
            };
        }
        patch.aggregation = parsed.aggregation;
    }

    if (parsed.sortOrder !== undefined) {
        if (!VALID_SORT_ORDERS.includes(parsed.sortOrder)) {
            return {
                ok: false,
                error: `Nieznany sortOrder "${parsed.sortOrder}". Dozwolone: ${VALID_SORT_ORDERS.join(", ")}.`,
            };
        }
        patch.sortOrder = parsed.sortOrder;
    }

    if (parsed.limit !== undefined) {
        if (parsed.limit === "all" || parsed.limit === null) {
            patch.limit = "all";
        } else if (
            typeof parsed.limit === "number" &&
            Number.isInteger(parsed.limit) &&
            parsed.limit > 0
        ) {
            patch.limit = String(parsed.limit);
        } else if (
            typeof parsed.limit === "string" &&
            /^\d+$/.test(parsed.limit) &&
            Number(parsed.limit) > 0
        ) {
            patch.limit = parsed.limit;
        } else {
            return {
                ok: false,
                error: 'Pole "limit" musi być dodatnią liczbą całkowitą lub "all".',
            };
        }
    }

    if (parsed.orientation !== undefined) {
        if (!VALID_ORIENTATIONS.includes(parsed.orientation)) {
            return {
                ok: false,
                error: `Nieznana orientacja "${parsed.orientation}". Dozwolone: vertical, horizontal.`,
            };
        }
        patch.orientation = parsed.orientation;
    }

    if (parsed.theme !== undefined) {
        if (!VALID_THEMES.includes(parsed.theme)) {
            return {
                ok: false,
                error: `Nieznany motyw "${parsed.theme}". Dozwolone: ${VALID_THEMES.join(", ")}.`,
            };
        }
        patch.theme = parsed.theme;
    }

    if (parsed.palette !== undefined) {
        if (!VALID_PALETTES.includes(parsed.palette)) {
            return {
                ok: false,
                error: `Nieznana paleta "${parsed.palette}". Dozwolone: ${VALID_PALETTES.join(", ")}.`,
            };
        }
        patch.palette = parsed.palette;
    }

    if (parsed.colorHex !== undefined) {
        if (
            typeof parsed.colorHex !== "string" ||
            !/^#[0-9a-fA-F]{6}$/.test(parsed.colorHex)
        ) {
            return {
                ok: false,
                error: 'Pole "colorHex" musi być kolorem HEX w formacie #RRGGBB.',
            };
        }
        patch.colorHex = parsed.colorHex;
    }

    for (const strKey of ["title", "xLabel", "yLabel"]) {
        if (parsed[strKey] !== undefined) {
            if (typeof parsed[strKey] !== "string") {
                return { ok: false, error: `Pole "${strKey}" musi być tekstem.` };
            }
            patch[strKey] = parsed[strKey];
        }
    }

    if (parsed.rotation !== undefined) {
        if (
            typeof parsed.rotation !== "number" ||
            !Number.isFinite(parsed.rotation) ||
            parsed.rotation < -90 ||
            parsed.rotation > 90
        ) {
            return {
                ok: false,
                error: 'Pole "rotation" musi być liczbą z zakresu od -90 do 90.',
            };
        }
        patch.rotation = parsed.rotation;
    }

    for (const boolKey of ["showGrid", "showValues"]) {
        if (parsed[boolKey] !== undefined) {
            if (typeof parsed[boolKey] !== "boolean") {
                return {
                    ok: false,
                    error: `Pole "${boolKey}" musi mieć wartość true lub false.`,
                };
            }
            patch[boolKey] = parsed[boolKey];
        }
    }

    if (parsed.filters !== undefined) {
        if (!Array.isArray(parsed.filters)) {
            return { ok: false, error: 'Pole "filters" musi być tablicą obiektów.' };
        }
        for (const f of parsed.filters) {
            if (!isPlainObject(f) || typeof f.column !== "string" || !f.column) {
                return {
                    ok: false,
                    error: 'Każdy filtr w "filters" musi posiadać pole tekstowe "column".',
                };
            }
        }
        patch.filters = parsed.filters;
    }

    if (parsed.layoutOverrides !== undefined) {
        if (!isPlainObject(parsed.layoutOverrides)) {
            return {
                ok: false,
                error: 'Pole "layoutOverrides" musi być obiektem JSON.',
            };
        }
        patch.layoutOverrides = parsed.layoutOverrides;
    }

    return { ok: true, patch };
}