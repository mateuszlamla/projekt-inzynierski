import { useState, useMemo, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import Editor from "@monaco-editor/react";
import { useChartStore } from "../../store/useChartStore";
import { useDatasetStore } from "../../store/useDatasetStore";
import { useThemeStore } from "../../store/useThemeStore";
import {
    buildChartSpecObject,
    serializeChartSpec,
    parseChartSpecJson,
} from "./chartSpec";
import { generatePolarsPlotlyCode } from "./chartCodeGen";

export function ChartSpecEditor({
    effX,
    effY,
    effColor,
    effSize,
    activeColumns = [],
}) {
    const navigate = useNavigate();
    const { fileId, fileName } = useDatasetStore();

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

    const highContrast = useThemeStore((s) => s.highContrast);
    const [codeMode, setCodeMode] = useState("json"); // "json" | "python"

    const specObject = useMemo(
        () =>
            buildChartSpecObject(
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

    const canonicalJson = useMemo(
        () => serializeChartSpec(specObject, { effX, effY, effColor, effSize }),
        [specObject, effX, effY, effColor, effSize]
    );

    const pythonScript = useMemo(
        () => generatePolarsPlotlyCode(specObject, { fileId, fileName }),
        [specObject, fileId, fileName]
    );

    const [editorText, setEditorText] = useState(canonicalJson);
    const [prevCanonical, setPrevCanonical] = useState(canonicalJson);
    const [specError, setSpecError] = useState(null);
    const [copied, setCopied] = useState(false);
    const [monacoInstance, setMonacoInstance] = useState(null);
    const [isEditingInMonaco, setIsEditingInMonaco] = useState(false);

    if (canonicalJson !== prevCanonical) {
        setPrevCanonical(canonicalJson);
        if (!isEditingInMonaco) {
            setEditorText(canonicalJson);
            setSpecError(null);
        }
    }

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
        if (codeMode !== "json") return;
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
            const targetText = codeMode === "json" ? editorText : pythonScript;
            await navigator.clipboard.writeText(targetText);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
        } catch {
            // Ignore clipboard errors
        }
    };

    const handleOpenInSandbox = () => {
        navigate("/script-editor", {
            state: {
                initialCode: pythonScript,
                sourceChartTitle: specObject.title || `${effY} wg ${effX}`,
                autoRun: true,
            },
        });
    };

    const isJsonMode = codeMode === "json";

    return (
        <div className="w-full h-full min-h-[460px] bg-slate-900 border border-slate-800 rounded-2xl shadow-xl flex flex-col overflow-hidden">
            {/* Nagłówek z przełącznikiem JSON vs Python */}
            <div className="px-4 py-2.5 bg-slate-950 border-b border-slate-800 flex items-center justify-between gap-2 flex-wrap shrink-0">
                <div className="flex items-center gap-2">
                    <div className="flex items-center gap-1 bg-slate-900 p-1 rounded-lg border border-slate-800">
                        <button
                            onClick={() => setCodeMode("json")}
                            className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition-all cursor-pointer ${isJsonMode
                                    ? "bg-brand text-on-brand shadow-xs"
                                    : "text-slate-400 hover:text-slate-200"
                                }`}
                        >
                            Specyfikacja JSON
                        </button>
                        <button
                            onClick={() => {
                                setIsEditingInMonaco(false);
                                setCodeMode("python");
                            }}
                            className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition-all cursor-pointer ${!isJsonMode
                                    ? "bg-emerald-600 text-white shadow-xs"
                                    : "text-slate-400 hover:text-slate-200"
                                }`}
                        >
                            Python (Polars + Plotly)
                        </button>
                    </div>

                    {isJsonMode && (
                        <span
                            className={`text-[10px] px-2 py-0.5 rounded-full font-semibold border shrink-0 ${specError
                                    ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                                    : "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
                                }`}
                        >
                            {specError ? "Błąd walidacji" : "GUI ↔ JSON"}
                        </span>
                    )}
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                    {isJsonMode ? (
                        <button
                            onClick={handleFormat}
                            className="px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-md text-[11px] font-semibold transition-colors cursor-pointer"
                            title="Przywróć sformatowany JSON z bieżącego stanu wykresu"
                        >
                            Formatuj
                        </button>
                    ) : (
                        <button
                            onClick={handleOpenInSandbox}
                            className="px-3 py-1 bg-emerald-600 hover:bg-emerald-500 text-white rounded-md text-[11px] font-semibold transition-colors cursor-pointer flex items-center gap-1 shadow-xs"
                            title="Przenieś wygenerowany skrypt do izolowanego Sandboxa i uruchom"
                        >
                            <span>🐍</span> Otwórz w Sandboxie →
                        </button>
                    )}
                    <button
                        onClick={handleCopy}
                        className="px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-brand-300 rounded-md text-[11px] font-semibold transition-colors cursor-pointer"
                    >
                        {copied ? "✓ Skopiowano" : "Kopiuj"}
                    </button>
                </div>
            </div>

            {/* Obszar Monaco Editora */}
            <div className="flex-1 min-h-[360px]">
                <Editor
                    height="100%"
                    language={isJsonMode ? "json" : "python"}
                    theme={highContrast ? "hc-black" : "vs-dark"}
                    value={isJsonMode ? editorText : pythonScript}
                    onChange={handleEditorChange}
                    onMount={handleEditorMount}
                    options={{
                        readOnly: !isJsonMode,
                        fontSize: 12.5,
                        fontFamily: "JetBrains Mono, Fira Code, Consolas, monospace",
                        minimap: { enabled: false },
                        scrollBeyondLastLine: false,
                        automaticLayout: true,
                        tabSize: isJsonMode ? 2 : 4,
                        formatOnPaste: true,
                        wordWrap: "on",
                        padding: { top: 12, bottom: 12 },
                    }}
                />
            </div>

            {/* Stopka statusu */}
            {isJsonMode && specError ? (
                <div className="px-4 py-2 bg-rose-950/90 border-t border-rose-800 text-rose-200 text-[11px] font-mono">
                    ⚠ {specError}
                </div>
            ) : (
                <div className="px-4 py-1.5 bg-slate-950/80 border-t border-slate-800 text-slate-500 text-[11px] flex items-center justify-between">
                    <span>
                        {isJsonMode ? (
                            <>
                                Edytuj dowolne pole lub obiekt <code>layoutOverrides</code>, aby
                                zaktualizować wykres na żywo
                            </>
                        ) : (
                            "Kliknij „Otwórz w Sandboxie”, aby zmodyfikować i uruchomić pełny kod Pythona w kontenerze Docker"
                        )}
                    </span>
                    <span className="font-mono">
                        {isJsonMode ? "chart_spec.json" : "export_chart.py"}
                    </span>
                </div>
            )}
        </div>
    );
}