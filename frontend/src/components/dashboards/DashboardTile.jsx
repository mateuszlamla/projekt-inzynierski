import { useState, useEffect, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { PlotlyChart } from "../common/PlotlyChart";
import { chartApi } from "../../api/charts";
import { SAMPLE_DATASET } from "../charts/chartConstants";
import {
    computeAggregatedData,
    computeDemoSeries,
    computeDemoHeatmap,
    buildPlotlyData,
    buildPlotlyLayout,
} from "../charts/chartBuilders";
import {
    getEffectiveTileFilters,
    applySourceHighlightToTraces,
    matchesDemoRow,
} from "./crossFilterUtils";
import { parseChartSpecJson } from "../charts/chartSpec";
import { useChartStore } from "../../store/useChartStore";
import { useDatasetStore, useDatasetName } from "../../store/useDatasetStore";

const AGG_LABELS = {
    sum: "Suma",
    mean: "Średnia",
    count: "Liczność",
    min: "Minimum",
    max: "Maksimum",
    median: "Mediana",
};

function formatKpiNumber(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) {
        return "—";
    }
    const num = Number(val);
    return num.toLocaleString("pl-PL", {
        maximumFractionDigits: Number.isInteger(num) ? 0 : 2,
    });
}

export function DashboardTile({
    tile,
    globalFilters = [],
    onRemove,
    onPlotlyClick,
    onPlotlySelected,
}) {
    const navigate = useNavigate();
    const updateConfig = useChartStore((s) => s.updateConfig);
    const selectDataset = useDatasetStore((s) => s.selectDataset);

    const [fetchState, setFetchState] = useState({
        key: null,
        data: null,
        error: null,
    });

    const cfg = useMemo(() => tile.config || {}, [tile.config]);
    const fileId = tile.file_id || null;
    const fileName = useDatasetName(fileId);
    const xCol = cfg.xAxis || "region";
    const yCol = cfg.yAxis || "sprzedaz_pln";
    const groupCol = cfg.groupCol || "";
    const sizeCol = cfg.sizeCol || "";
    const chartType = cfg.chartType || "bar";
    const aggregation = cfg.aggregation || "sum";

    const isFilterSource = useMemo(
        () =>
            (globalFilters || []).some(
                (f) => f.sourceTileId && f.sourceTileId === tile.id
            ),
        [globalFilters, tile.id]
    );

    const mergedFilters = useMemo(() => {
        const own = Array.isArray(cfg.filters) ? cfg.filters : [];
        const effectiveGlobal = getEffectiveTileFilters(tile, globalFilters);
        return [...own, ...effectiveGlobal].map((f) => ({
            column: f.column,
            operator: f.operator || "eq",
            value: f.value,
        }));
    }, [cfg.filters, tile, globalFilters]);

    const requestPayload = useMemo(() => {
        if (tile.type === "sandbox_chart" || !fileId) return null;
        return {
            file_id: fileId,
            x_col: xCol,
            y_col: yCol,
            group_col: groupCol || null,
            size_col: sizeCol || null,
            aggregation:
                tile.type === "chart" && (chartType === "scatter" || chartType === "box")
                    ? "raw"
                    : aggregation,
            sort_order: cfg.sortOrder || "none",
            limit:
                !cfg.limit || cfg.limit === "all"
                    ? null
                    : parseInt(cfg.limit, 10),
            chart_type: chartType,
            filters: mergedFilters.length > 0 ? mergedFilters : null,
        };
    }, [
        tile.type,
        fileId,
        xCol,
        yCol,
        groupCol,
        sizeCol,
        chartType,
        aggregation,
        cfg.sortOrder,
        cfg.limit,
        mergedFilters,
    ]);

    const requestKey = useMemo(
        () => (requestPayload ? JSON.stringify(requestPayload) : null),
        [requestPayload]
    );

    const loading = Boolean(requestKey && fetchState.key !== requestKey);
    const tileData = requestKey ? fetchState.data : null;
    const tileError =
        requestKey && fetchState.key === requestKey ? fetchState.error : null;

    useEffect(() => {
        if (!requestPayload || !requestKey) return;

        let active = true;

        chartApi
            .getChartData(requestPayload)
            .then((res) => {
                if (!active) return;
                setFetchState({ key: requestKey, data: res, error: null });
            })
            .catch((err) => {
                if (!active) return;
                setFetchState({
                    key: requestKey,
                    data: null,
                    error:
                        err.response?.data?.detail ||
                        err.message ||
                        "Błąd danych kafelka",
                });
            });

        return () => {
            active = false;
        };
    }, [requestPayload, requestKey]);

    const filteredDemoRows = useMemo(() => {
        if (fileId || tile.type === "sandbox_chart") return [];
        return SAMPLE_DATASET.filter((row) => matchesDemoRow(row, mergedFilters));
    }, [fileId, tile.type, mergedFilters]);

    const demoAgg = useMemo(() => {
        if (fileId || tile.type === "sandbox_chart") {
            return { labels: [], values: [], sizes: null };
        }
        return computeAggregatedData(
            filteredDemoRows,
            xCol,
            yCol,
            aggregation,
            cfg.sortOrder || "none",
            cfg.limit || "all",
            sizeCol
        );
    }, [
        fileId,
        tile.type,
        filteredDemoRows,
        xCol,
        yCol,
        aggregation,
        cfg.sortOrder,
        cfg.limit,
        sizeCol,
    ]);

    const demoSeries = useMemo(() => {
        if (fileId || tile.type !== "chart" || !groupCol) return null;
        return computeDemoSeries(
            filteredDemoRows,
            xCol,
            yCol,
            groupCol,
            sizeCol,
            aggregation,
            chartType,
            cfg.sortOrder || "none",
            cfg.limit || "all"
        );
    }, [
        fileId,
        tile.type,
        groupCol,
        filteredDemoRows,
        xCol,
        yCol,
        sizeCol,
        aggregation,
        chartType,
        cfg.sortOrder,
        cfg.limit,
    ]);

    const kpiValue = useMemo(() => {
        if (tile.type !== "kpi") return null;
        if (fileId) {
            const summary = tileData?.summary;
            if (!summary) return null;
            if (aggregation === "mean") return summary.mean;
            if (aggregation === "min") return summary.min;
            if (aggregation === "max") return summary.max;
            return summary.total_sum;
        }
        const vals = demoAgg.values;
        if (!vals.length) return 0;
        if (aggregation === "mean") {
            return vals.reduce((a, b) => a + b, 0) / vals.length;
        }
        if (aggregation === "min") return Math.min(...vals);
        if (aggregation === "max") return Math.max(...vals);
        return vals.reduce((a, b) => a + b, 0);
    }, [tile.type, fileId, tileData, aggregation, demoAgg.values]);

    const { plotData, plotLayout } = useMemo(() => {
        if (tile.type === "sandbox_chart") {
            return {
                plotData: cfg.plotlyData || [],
                plotLayout: {
                    ...(cfg.plotlyLayout || {}),
                    title: undefined,
                    autosize: true,
                    margin: { l: 45, r: 20, t: 20, b: 40 },
                },
            };
        }

        if (tile.type !== "chart") {
            return { plotData: [], plotLayout: {} };
        }

        const aggObj = fileId
            ? {
                labels: tileData?.x || [],
                values: tileData?.y || [],
                sizes: tileData?.sizes || null,
            }
            : demoAgg;

        const traces = buildPlotlyData({
            aggregatedData: aggObj,
            chartType,
            effX: xCol,
            effY: yCol,
            effSize: sizeCol,
            aggregation,
            datasetToUse: SAMPLE_DATASET,
            isBackendData: Boolean(fileId),
            series: fileId ? tileData?.series : demoSeries,
            heatmapData:
                chartType === "heatmap"
                    ? fileId
                        ? tileData?.heatmap
                        : computeDemoHeatmap(
                            filteredDemoRows,
                            xCol,
                            yCol,
                            groupCol,
                            aggregation
                        )
                    : null,
            sizes: aggObj.sizes,
            counts: fileId ? tileData?.counts : null,
            meta: fileId ? tileData?.meta : null,
            colorHex: cfg.colorHex || "#a855f7",
            palette: cfg.palette || "custom",
            theme: cfg.theme || "white",
            showValues: Boolean(cfg.showValues),
            orientation: cfg.orientation || "vertical",
            filteredDemoRows,
            tile,
            globalFilters,
        });

        const layout = buildPlotlyLayout({
            effX: xCol,
            effY: yCol,
            effColor: groupCol,
            effSize: sizeCol,
            aggregation,
            chartType,
            title: "",
            xLabel: cfg.xLabel || "",
            yLabel: cfg.yLabel || "",
            showGrid: cfg.showGrid !== false,
            showValues: Boolean(cfg.showValues),
            rotation: cfg.rotation ?? 45,
            colorHex: cfg.colorHex || "#a855f7",
            theme: cfg.theme || "white",
            palette: cfg.palette || "custom",
            orientation: cfg.orientation || "vertical",
            sortOrder: cfg.sortOrder || "none",
            limit: cfg.limit || "all",
            layoutOverrides: {
                margin: { l: 48, r: 20, t: 18, b: 42 },
                ...(cfg.layoutOverrides || {}),
                title: { text: "" },
            },
        });
        const highlightedTraces = applySourceHighlightToTraces(
            traces,
            tile,
            globalFilters
        );

        return { plotData: highlightedTraces, plotLayout: layout };
    }, [
        tile,
        cfg,
        fileId,
        tileData,
        demoAgg,
        demoSeries,
        filteredDemoRows,
        chartType,
        xCol,
        yCol,
        groupCol,
        sizeCol,
        aggregation,
        globalFilters,
    ]);

    const handleEditInCreator = () => {
        const parsed = parseChartSpecJson(JSON.stringify(cfg));
        if (parsed.ok) {
            updateConfig(parsed.patch);
        }
        if (fileId) {
            selectDataset(fileId);
        }
        navigate("/charts/new");
    };

    const isDarkTile = tile.type === "chart" && cfg.theme === "dark";

    return (
        <div
            className={`h-full w-full rounded-xl border shadow-xs flex flex-col overflow-hidden select-none transition-shadow ${isFilterSource ? "ring-2 ring-purple-500 border-purple-400" : ""
                } ${isDarkTile
                    ? "bg-slate-900 border-slate-800 text-slate-100"
                    : "bg-white border-slate-200 text-slate-800"
                }`}
        >
            {/* Uchwyt przeciągania kafelka */}
            < div
                className={`tile-drag-handle px-3.5 py-2 border-b flex items-center justify-between gap-2 cursor-move shrink-0 ${isDarkTile
                    ? "bg-slate-950/70 border-slate-800"
                    : "bg-slate-50/80 border-slate-100"
                    }`}
            >
                <div className="flex items-center gap-2 min-w-0">
                    <span className="text-slate-400 text-xs">⠿</span>
                    <h3 className="font-bold text-xs truncate">
                        {tile.title || `${yCol} wg ${xCol}`}
                    </h3>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-200/70 text-slate-600 font-mono shrink-0">
                        {tile.type === "kpi"
                            ? "KPI"
                            : tile.type === "sandbox_chart"
                                ? "Sandbox"
                                : chartType.toUpperCase()}
                    </span>
                    {isFilterSource && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-purple-100 text-purple-700 font-semibold shrink-0">
                            🎯 Filtruje
                        </span>
                    )}
                </div>

                <div className="tile-no-drag flex items-center gap-1 shrink-0">
                    {tile.type === "chart" && (
                        <button
                            type="button"
                            onClick={handleEditInCreator}
                            className="text-[11px] px-1.5 py-0.5 rounded hover:bg-purple-100 text-slate-400 hover:text-purple-700 transition-colors cursor-pointer"
                            title="Otwórz i edytuj w Kreatorze Wykresów"
                        >
                            ✎
                        </button>
                    )}
                    <button
                        type="button"
                        onClick={() => onRemove?.(tile.id)}
                        className="text-[11px] px-1.5 py-0.5 rounded hover:bg-rose-100 text-slate-400 hover:text-rose-600 transition-colors cursor-pointer"
                        title="Usuń kafelek z dashboardu"
                    >
                        ✕
                    </button>
                </div>
            </div >

            {/* Wnętrze kafelka */}
            < div className="tile-no-drag flex-1 min-h-0 p-3 flex flex-col justify-center overflow-hidden" >
                {
                    tileError ? (
                        <div className="text-xs text-rose-600 bg-rose-50 border border-rose-200 rounded-lg p-3 text-center" >
                            {tileError}
                        </div>
                    ) : tile.type === "kpi" ? (
                        <div className="flex flex-col justify-between h-full px-1">
                            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                                {AGG_LABELS[aggregation] || "Wartość"} • {yCol}
                            </span>
                            <div className="text-2xl font-extrabold text-slate-800 truncate my-1">
                                {loading ? "..." : formatKpiNumber(kpiValue)}
                            </div>
                            <div className="flex items-center justify-between text-[10px] text-slate-400">
                                <span className="truncate">{fileName || "Szablon demo"}</span>
                                {tileData?.summary?.categories_count !== undefined && (
                                    <span>Grupy: {tileData.summary.categories_count}</span>
                                )}
                            </div>
                        </div>
                    ) : (
                        <div className="w-full h-full min-h-0">
                            <PlotlyChart
                                data={plotData}
                                layout={plotLayout}
                                config={{ displayModeBar: "hover" }}
                                isLoading={loading}
                                onClick={(e) => onPlotlyClick?.(tile, e)}
                                onSelected={(e) => onPlotlySelected?.(tile, e)}
                                style={{ width: "100%", height: "100%", minHeight: "120px" }}
                            />
                        </div>
                    )}
            </div >
        </div >
    );
}