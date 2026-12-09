import { useState, useMemo, useEffect } from "react";
import Editor from "@monaco-editor/react";
import { useChartStore } from "../../store/useChartStore";
import { serializeChartSpec, parseChartSpecJson } from "./chartSpec";

export function ChartSpecEditor({
    effX,
    effY,
    effColor,
    effSize,
    activeColumns = [],
}) {
    const chartType = useChartStore((s) => s.chartType);
    const xAxis = useChartStore((s) => s.xAxis);
    const yAxis = useChartStore((s) => s.yAxis);
    const color = useChartStore((s) => s.color);
    const size = useChartStore((s) => s.size);
    const aggregation = useChartStore((s) => s.aggregation);
    const sortOrder = useChartStore((s) => s.sortOrder);
    const limit = useChartStore((s) => s.limit);
    const orientation = useChartStore((s) => s.orientation);
    const theme = useChartStore((s) => s.theme);
    const palette = useChartStore((s) => s.palette);
    const colorHex = useChartStore((s) => s.colorHex);
    const title = useChartStore((s) => s.title);
    const xLabel = useChartStore((s) => s.xLabel);
    const yLabel = useChartStore((s) => s.yLabel);
    const rotation = useChartStore((s) => s.rotation);
    const showGrid = useChartStore((s) => s.showGrid);
    const showValues = useChartStore((s) => s.showValues);
    const filters = useChartStore((s) => s.filters);
    const layoutOverrides = useChartStore((s) => s.layoutOverrides);
    const updateConfig = useChartStore((s) => s.updateConfig);

    const canonicalJson = useMemo(
        () =>
            serializeChartSpec(
                {
                    chartType,
                    xAxis,
                    yAxis,
                    color,
                    size,
                    aggregation,
                    sortOrder,
                    limit,
                    orientation,
                    theme,
                    palette,
                    colorHex,
                    title,
                    xLabel,
                    yLabel,
                    rotation,
                    showGrid,
                    showValues,
                    filters,
                    layoutOverrides,
                },
                { effX, effY, effColor, effSize }
            ),
        [
            chartType,
            xAxis,
            yAxis,
            color,
            size,
            aggregation,
            sortOrder,
            limit,
            orientation,
            theme,
            palette,
            colorHex,
            title,
            xLabel,
            yLabel,
            rotation,
            showGrid,
            showValues,
            filters,
            layoutOverrides,
            effX,
            effY,
            effColor,
            effSize,
        ]
    );

    const [editorText, setEditorText] = useState(canonicalJson);
    const [prevCanonical, setPrevCanonical] = useState(canonicalJson);
    const [specError, setSpecError] = useState(null);
    const [copied, setCopied] = useState(false);
    const [monacoInstance, setMonacoInstance] = useState(null);
    const [isEditingInMonaco, setIsEditingInMonaco] = useState(false);

    // Sync GUI -> Monaco immediately whenever GUI state changes outside of active typing in Monaco
    if (canonicalJson !== prevCanonical) {
        setPrevCanonical(canonicalJson);
        if (!isEditingInMonaco) {
            setEditorText(canonicalJson);
            setSpecError(null);
        }
    }

    // Register column name completions inside JSON strings
    useEffect(() => {
        if (!monacoInstance || !activeColumns.length) return;
        const disposable = monacoInstance.languages.registerCompletionItemProvider(
            "json",
            {
                provideCompletionItems: (model, position) => {
                    const word = model.getWordUntilPosition(position);
                    const range = {
                        startLineNumber: position.lineNumber,
                        endLineNumber: position.lineNumber,
                        startColumn: word.startColumn,
                        endColumn: word.endColumn,
                    };
                    return {
                        suggestions: activeColumns.map((col) => ({
                            label: col.name,
                            kind: monacoInstance.languages.CompletionItemKind.Field,
                            insertText: col.name,
                            detail: col.dtype || col.type,
                            range,
                        })),
                    };
                },
            }
        );
        return () => disposable.dispose();
    }, [monacoInstance, activeColumns]);

    const handleEditorMount = (editor, monaco) => {
        setMonacoInstance(monaco);
        editor.onDidFocusEditorText(() => {
            setIsEditingInMonaco(true);
        });
        editor.onDidBlurEditorText(() => {
            setIsEditingInMonaco(false);
        });
    };

    const handleEditorChange = (nextValue) => {
        const raw = nextValue ?? "";
        setEditorText(raw);
        setIsEditingInMonaco(true);

        const result = parseChartSpecJson(raw);
        if (!result.ok) {
            setSpecError(result.error);
            return;
        }

        setSpecError(null);
        updateConfig(result.patch);
    };

    const handleFormat = () => {
        setIsEditingInMonaco(false);
        setEditorText(canonicalJson);
        setSpecError(null);
    };

    const handleCopy = async () => {
        try {
            await navigator.clipboard.writeText(editorText);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
        } catch {
            // Ignore clipboard permission errors
        }
    };

    return (
        <div className="w-full h-full min-h-[460px] bg-slate-900 border border-slate-800 rounded-2xl shadow-xl flex flex-col overflow-hidden">
            {/* Nagłówek edytora hybrydowego */}
            <div className="px-4 py-3 bg-slate-950 border-b border-slate-800 flex items-center justify-between gap-2 shrink-0">
                <div className="flex items-center gap-2.5 min-w-0">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-200">
                        Specyfikacja JSON
                    </span>
                    <span
                        className={`text-[10px] px-2 py-0.5 rounded-full font-semibold border shrink-0 ${specError
                            ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                            : "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
                            }`}
                    >
                        {specError ? "Edycja / Błąd walidacji" : "GUI ↔ JSON aktywne"}
                    </span>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                    <button
                        onClick={handleFormat}
                        className="px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-md text-[11px] font-semibold transition-colors cursor-pointer"
                        title="Przywróć sformatowany JSON z bieżącego stanu wykresu"
                    >
                        Formatuj
                    </button>
                    <button
                        onClick={handleCopy}
                        className="px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-purple-300 rounded-md text-[11px] font-semibold transition-colors cursor-pointer"
                    >
                        {copied ? "✓ Skopiowano" : "Kopiuj"}
                    </button>
                </div>
            </div>

            {/* Obszar Monaco Editora */}
            <div className="flex-1 min-h-[360px]">
                <Editor
                    height="100%"
                    language="json"
                    theme="vs-dark"
                    value={editorText}
                    onChange={handleEditorChange}
                    onMount={handleEditorMount}
                    options={{
                        fontSize: 12.5,
                        fontFamily: "JetBrains Mono, Fira Code, Consolas, monospace",
                        minimap: { enabled: false },
                        scrollBeyondLastLine: false,
                        automaticLayout: true,
                        tabSize: 2,
                        formatOnPaste: true,
                        wordWrap: "on",
                        padding: { top: 12, bottom: 12 },
                    }}
                />
            </div>

            {/* Stopka statusu / błędów walidacji */}
            {specError ? (
                <div className="px-4 py-2 bg-rose-950/90 border-t border-rose-800 text-rose-200 text-[11px] font-mono">
                    ⚠ {specError}
                </div>
            ) : (
                <div className="px-4 py-1.5 bg-slate-950/80 border-t border-slate-800 text-slate-500 text-[11px] flex items-center justify-between">
                    <span>
                        Edytuj dowolne pole lub obiekt <code>layoutOverrides</code>, aby
                        zaktualizować wykres na żywo
                    </span>
                    <span className="font-mono">chart_spec.json</span>
                </div>
            )}
        </div>
    );
}