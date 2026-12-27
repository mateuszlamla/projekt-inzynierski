import { useState, useEffect, useMemo } from "react";
import { datasetApi } from "../../api/datasets";
import { SAMPLE_DATASET } from "../charts/chartConstants";
import { formatFilterChipLabel } from "./crossFilterUtils";

const DEMO_COLUMNS = Object.keys(SAMPLE_DATASET[0] || {});

export function DashboardFilterBar({
    dashboard,
    onAddManualFilter,
    onRemoveFilter,
    onClearAll,
}) {
    const [isAdding, setIsAdding] = useState(false);
    const [fetchedColumnsMap, setFetchedColumnsMap] = useState({});
    const [column, setColumn] = useState("");
    const [operator, setOperator] = useState("eq");
    const [value, setValue] = useState("");

    const activeFileId = useMemo(() => {
        if (dashboard?.file_id) return dashboard.file_id;
        const tileWithFile = (dashboard?.tiles || []).find((t) => t.file_id);
        return tileWithFile?.file_id || null;
    }, [dashboard]);

    useEffect(() => {
        if (!activeFileId || fetchedColumnsMap[activeFileId]) return;

        let active = true;
        datasetApi
            .getViewData(activeFileId, 1)
            .then((res) => {
                if (!active || !Array.isArray(res?.columns)) return;
                setFetchedColumnsMap((prev) => ({
                    ...prev,
                    [activeFileId]: res.columns,
                }));
            })
            .catch(() => { });

        return () => {
            active = false;
        };
    }, [activeFileId, fetchedColumnsMap]);

    const availableColumns = useMemo(() => {
        if (activeFileId && fetchedColumnsMap[activeFileId]?.length) {
            return fetchedColumnsMap[activeFileId];
        }
        const tileCols = new Set();
        for (const t of dashboard?.tiles || []) {
            if (t.config?.xAxis) tileCols.add(t.config.xAxis);
            if (t.config?.yAxis) tileCols.add(t.config.yAxis);
            if (t.config?.groupCol) tileCols.add(t.config.groupCol);
        }
        if (tileCols.size > 0) return [...tileCols];
        return DEMO_COLUMNS;
    }, [activeFileId, fetchedColumnsMap, dashboard]);

    const effectiveCol =
        column && availableColumns.includes(column)
            ? column
            : availableColumns[0] || "";

    const filters = dashboard?.global_filters || [];

    const handleSubmit = (e) => {
        e.preventDefault();
        if (!effectiveCol || value.trim() === "") return;

        const trimmed = value.trim();
        const numericOperators = ["gt", "gte", "lt", "lte"];
        const parsedVal =
            numericOperators.includes(operator) && !Number.isNaN(Number(trimmed))
                ? Number(trimmed)
                : trimmed;

        onAddManualFilter({
            column: effectiveCol,
            operator,
            value: parsedVal,
            fileId: activeFileId,
        });
        setValue("");
        setIsAdding(false);
    };

    return (
        <div className="bg-slate-50 border-b border-slate-200 px-6 py-2.5 flex items-center justify-between gap-3 flex-wrap text-xs shrink-0">
            <div className="flex items-center gap-2 flex-wrap">
                <span className="font-bold text-slate-500 uppercase tracking-wider text-[11px] shrink-0">
                    Filtry ({filters.length}):
                </span>

                {filters.length === 0 ? (
                    <span className="text-[11px] text-slate-400 italic">
                        Kliknij słupek / wycinek albo zaznacz obszar na wykresie, aby
                        filtrować powiązane kafelki (Cross-filtering)
                    </span>
                ) : (
                    filters.map((flt, idx) => {
                        const isCross = Boolean(flt.sourceTileId);
                        const key = flt.id || `${flt.column}_${idx}`;
                        return (
                            <span
                                key={key}
                                className={`px-2.5 py-1 rounded-lg font-medium flex items-center gap-1.5 shadow-2xs border ${isCross
                                        ? "bg-brand-50 border-brand-200 text-brand-800"
                                        : "bg-blue-50 border-blue-200 text-blue-800"
                                    }`}
                                title={
                                    isCross
                                        ? `Cross-filter z kafelka: ${flt.sourceTitle}`
                                        : "Ręczny filtr globalny"
                                }
                            >
                                <span>{isCross ? "🎯" : "🌐"}</span>
                                <span className="font-mono text-[11px]">
                                    {formatFilterChipLabel(flt)}
                                </span>
                                <button
                                    type="button"
                                    onClick={() => onRemoveFilter(flt.id)}
                                    className="ml-0.5 text-slate-400 hover:text-rose-600 font-bold cursor-pointer"
                                    title="Usuń ten filtr"
                                >
                                    ✕
                                </button>
                            </span>
                        );
                    })
                )}

                {filters.length > 0 && (
                    <button
                        type="button"
                        onClick={onClearAll}
                        className="text-rose-500 hover:text-rose-700 text-[11px] font-semibold underline ml-1 cursor-pointer"
                    >
                        Wyczyść wszystkie
                    </button>
                )}
            </div>

            {/* Dodawanie ręcznego filtra globalnego */}
            <div className="flex items-center gap-2">
                {isAdding ? (
                    <form
                        onSubmit={handleSubmit}
                        className="flex items-center gap-1.5 flex-wrap"
                    >
                        <select
                            value={effectiveCol}
                            onChange={(e) => setColumn(e.target.value)}
                            className="bg-white border border-slate-300 rounded-lg px-2 py-1 text-xs outline-none focus:border-brand-500"
                        >
                            {availableColumns.map((col) => (
                                <option key={col} value={col}>
                                    {col}
                                </option>
                            ))}
                        </select>

                        <select
                            value={operator}
                            onChange={(e) => setOperator(e.target.value)}
                            className="bg-white border border-slate-300 rounded-lg px-2 py-1 text-xs outline-none focus:border-brand-500"
                        >
                            <option value="eq">=</option>
                            <option value="neq">≠</option>
                            <option value="gt">&gt;</option>
                            <option value="gte">≥</option>
                            <option value="lt">&lt;</option>
                            <option value="lte">≤</option>
                            <option value="contains">zawiera</option>
                        </select>

                        <input
                            type="text"
                            required
                            autoFocus
                            value={value}
                            onChange={(e) => setValue(e.target.value)}
                            placeholder="Wartość..."
                            className="bg-white border border-slate-300 rounded-lg px-2.5 py-1 text-xs outline-none focus:border-brand-500 w-28"
                        />

                        <button
                            type="submit"
                            className="px-2.5 py-1 bg-brand-accent hover:bg-brand-accent-hover text-on-brand font-semibold rounded-lg text-xs cursor-pointer"
                        >
                            Zastosuj
                        </button>
                        <button
                            type="button"
                            onClick={() => setIsAdding(false)}
                            className="px-2 py-1 text-slate-400 hover:text-slate-600 text-xs cursor-pointer"
                        >
                            Anuluj
                        </button>
                    </form>
                ) : (
                    <button
                        type="button"
                        onClick={() => setIsAdding(true)}
                        className="px-2.5 py-1 bg-white hover:bg-slate-100 text-slate-700 border border-slate-200 rounded-lg font-semibold text-[11px] shadow-2xs cursor-pointer"
                    >
                        + Filtr globalny
                    </button>
                )}
            </div>
        </div>
    );
}