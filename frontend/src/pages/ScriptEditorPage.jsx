import { useState, useRef, useEffect } from "react";
import Editor from "@monaco-editor/react";
import { useDatasetStore } from "../store/useDatasetStore";
import { useThemeStore } from "../store/useThemeStore";
import { sandboxApi } from "../api/sandbox";
import { SandboxTerminal } from "../components/sandbox/SandboxTerminal";
import { useLocation } from "react-router-dom";

function buildTemplate(fileId, fileName, columns = []) {
  if (!fileId) {
    return `# Środowisko izolowane Sandbox (Docker • Python 3.11 • Polars)
# Brak wgranego zbioru danych — zmienna \`df\` ma wartość None.
# Poniżej tworzymy przykładową ramkę danych do testów:
import polars as pl
import numpy as np

df = pl.DataFrame({
    "kategoria": ["Elektronika", "Odzież", "Dom", "Sport"],
    "sprzedaz": [14500, 8200, 11300, 6900],
    "marza": [0.22, 0.35, 0.28, 0.31],
})

print(f"Wymiary ramki danych: {df.shape}")
print(df)
`;
  }

  const colsComment =
    columns.length > 0
      ? `# Dostępne kolumny (${columns.length}): ${columns.join(", ")}`
      : "# Dostępne kolumny: brak metadanych";

  return `# Środowisko izolowane Sandbox (Docker • Python 3.11 • Polars)
# Aktywny zbiór: ${fileName || fileId} (zmienna \`df\` jest już wczytana i gotowa do użycia!)
${colsComment}
import polars as pl
import numpy as np

# 1. Podstawowe informacje o aktywnej ramce \`df\`
print(f"Załadowano ramkę danych o wymiarach: {df.shape}")
print(df.head(5))

# 2. Raport braków danych w kolumnach
summary = df.null_count()
print("\\nLiczba braków danych:")
print(summary)
`;
}

function buildChartTemplate(fileId, fileName, columns = []) {
  if (fileId && columns.length >= 2) {
    const xCol = columns[0];
    const yCol = columns[1];
    return `# Przykład generowania wykresu Plotly w Sandboxie ze zbioru: ${fileName || fileId}
import polars as pl
import plotly.graph_objects as go

sample = df.head(20)
fig = go.Figure(
    data=[go.Bar(x=sample["${xCol}"].to_list(), y=sample["${yCol}"].to_list(), marker_color="#8b5cf6")],
    layout=go.Layout(title="Podgląd: ${yCol} wg ${xCol}", xaxis_title="${xCol}", yaxis_title="${yCol}"),
)
print(f"Wygenerowano wykres dla {sample.height} wierszy.")
`;
  }

  return `# Przykład generowania interaktywnego wykresu Plotly w Sandboxie
import plotly.graph_objects as go

kategorie = ["Q1", "Q2", "Q3", "Q4"]
przychody = [120, 185, 160, 240]

fig = go.Figure(
    data=[go.Bar(x=kategorie, y=przychody, marker_color="#8b5cf6")],
    layout=go.Layout(title="Przychody kwartalne (Sandbox)", xaxis_title="Kwartał", yaxis_title="Przychód (tys. PLN)"),
)
print("Wykres wygenerowany pomyślnie!")
`;
}

export default function ScriptEditorPage() {
  const location = useLocation();
  const handoffCode = location.state?.initialCode || null;
  const handoffAutoRun = Boolean(location.state?.autoRun);
  const handoffTitle = location.state?.sourceChartTitle || null;

  const { fileId, fileName, columns, rowsCount, uploadFile } =
    useDatasetStore();

  const editorRef = useRef(null);
  const autoRanRef = useRef(false);
  const isMountedRef = useRef(true);
  const highContrast = useThemeStore((s) => s.highContrast);
  const [monacoInstance, setMonacoInstance] = useState(null);
  const [isRunning, setIsRunning] = useState(false);
  const [uploadLoading, setUploadLoading] = useState(false);
  const [executionResult, setExecutionResult] = useState(null);
  const [activeDockTab, setActiveDockTab] = useState("terminal");

  const splitContainerRef = useRef(null);
  const [consoleHeight, setConsoleHeight] = useState(256);
  const [isResizing, setIsResizing] = useState(false);

  const [code, setCode] = useState(
    () => handoffCode || buildTemplate(fileId, fileName, columns)
  );

  // Po zmianie aktywnego zbioru danych edytor aktualizuje szablon startowy
  const datasetKey = `${fileId}|${fileName}|${columns.join(",")}`;
  const [templateKey, setTemplateKey] = useState(datasetKey);
  if (templateKey !== datasetKey) {
    setTemplateKey(datasetKey);
    setCode(buildTemplate(fileId, fileName, columns));
  }

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  // Automatyczne uruchomienie skryptu przekazanego z Kreatora Wykresów (odporne na StrictMode)
  useEffect(() => {
    if (!handoffCode || !handoffAutoRun || autoRanRef.current) return;
    autoRanRef.current = true;
    window.history.replaceState({}, "");

    setIsRunning(true);
    sandboxApi
      .runScript(handoffCode, fileId)
      .then((res) => {
        if (!isMountedRef.current) return;
        setExecutionResult(res);
        if (res.stderr && (res.exit_code !== 0 || res.timed_out)) {
          setActiveDockTab("terminal");
        } else if (res.chart_data || (res.table_data && !res.stdout?.trim())) {
          setActiveDockTab("preview");
        }
      })
      .catch((err) => {
        if (!isMountedRef.current) return;
        setExecutionResult({
          stdout: "",
          stderr: err?.message || "Błąd komunikacji z serwerem Sandboxa.",
          exit_code: 1,
          timed_out: false,
          execution_time_ms: 0,
          chart_data: null,
          table_data: null,
        });
        setActiveDockTab("terminal");
      })
      .finally(() => {
        if (isMountedRef.current) setIsRunning(false);
      });
  }, [handoffCode, handoffAutoRun, fileId]);

  // Rejestracja podpowiedzi kolumn (Autocomplete) w Monaco Editorze
  useEffect(() => {
    if (!monacoInstance || !columns.length) return;

    const disposable = monacoInstance.languages.registerCompletionItemProvider(
      "python",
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
            suggestions: columns.map((col) => ({
              label: col,
              kind: monacoInstance.languages.CompletionItemKind.Field,
              insertText: `"${col}"`,
              detail: `Kolumna zbioru ${fileName || "df"}`,
              range,
            })),
          };
        },
      },
    );

    return () => disposable.dispose();
  }, [monacoInstance, columns, fileName]);

  const handleEditorDidMount = (editor, monaco) => {
    editorRef.current = editor;
    setMonacoInstance(monaco);
  };

  const handleInsertColumn = (colName) => {
    const editor = editorRef.current;
    if (!editor) return;
    const selection = editor.getSelection();
    if (!selection) return;

    editor.executeEdits("insert-column", [
      {
        range: selection,
        text: `"${colName}"`,
        forceMoveMarkers: true,
      },
    ]);
    editor.focus();
  };

  const handleQuickUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadLoading(true);
    try {
      await uploadFile(file);
    } catch {
      // Błąd obsłużony w useDatasetStore
    } finally {
      setUploadLoading(false);
      e.target.value = "";
    }
  };

  const handleResizeStart = (e) => {
    e.preventDefault();
    setIsResizing(true);
    const startY = e.clientY;
    const startHeight = consoleHeight;

    const onMouseMove = (moveEvent) => {
      const deltaY = startY - moveEvent.clientY;
      const containerHeight =
        splitContainerRef.current?.getBoundingClientRect().height || 700;
      const maxHeight = Math.max(160, containerHeight - 140);
      const nextHeight = Math.min(
        maxHeight,
        Math.max(100, startHeight + deltaY),
      );
      setConsoleHeight(nextHeight);
    };

    const onMouseUp = () => {
      setIsResizing(false);
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };

    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
  };

  const handleRun = async () => {
    setIsRunning(true);
    try {
      const res = await sandboxApi.runScript(code, fileId);
      setExecutionResult(res);
      if (res.stderr && (res.exit_code !== 0 || res.timed_out)) {
        setActiveDockTab("terminal");
      } else if (res.chart_data || (res.table_data && !res.stdout?.trim())) {
        setActiveDockTab("preview");
      }
    } catch (err) {
      setExecutionResult({
        stdout: "",
        stderr: err?.message || "Błąd komunikacji z serwerem Sandboxa.",
        exit_code: 1,
        timed_out: false,
        execution_time_ms: 0,
        chart_data: null,
        table_data: null,
      });
      setActiveDockTab("terminal");
    } finally {
      setIsRunning(false);
    }
  };

  return (
    <div className="flex flex-col h-full w-full bg-slate-900 font-sans text-slate-100 overflow-hidden">
      {/* Pasek narzędziowy Sandboxa */}
      <div className="bg-slate-950 border-b border-slate-800 px-6 py-3 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3 flex-wrap">
          <span className="text-sm font-bold text-white flex items-center gap-2">
            <span>🐍</span> Notatnik Skryptowy Pythona (Sandbox)
          </span>
          <div className="flex items-center gap-2">
            <span className="text-[10px] bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 px-2 py-0.5 rounded-full font-semibold">
              Docker Izolowany
            </span>
            <span className="text-[10px] bg-slate-800 text-slate-400 px-2 py-0.5 rounded-full font-mono">
              Limit: 4GB RAM • Timeout: 8s
            </span>
            {handoffTitle && (
              <span className="text-[10px] bg-brand-500/20 text-brand-300 border border-brand-500/30 px-2 py-0.5 rounded-full font-semibold">
                Z Kreatora: {handoffTitle}
              </span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={() => setCode(buildTemplate(fileId, fileName, columns))}
            disabled={isRunning}
            className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-lg text-xs font-medium transition-colors cursor-pointer disabled:opacity-50"
            title="Przywróć domyślny szablon kodu"
          >
            Resetuj szablon
          </button>
          <button
            onClick={handleRun}
            disabled={isRunning}
            className="flex items-center gap-2 px-4 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white font-semibold rounded-lg text-xs transition-all shadow-md shadow-emerald-900/30 cursor-pointer disabled:opacity-50"
          >
            <span>▶</span> {isRunning ? "Wykonywanie..." : "Uruchom skrypt"}
          </button>
          <button
            onClick={() =>
              setCode(buildChartTemplate(fileId, fileName, columns))
            }
            disabled={isRunning}
            className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-brand-300 rounded-lg text-xs font-medium transition-colors cursor-pointer disabled:opacity-50"
            title="Wstaw przykładowy skrypt generujący wykres Plotly"
          >
            Przykład wykresu
          </button>
        </div>
      </div>

      {/* Pasek aktywnego zbioru i podpowiedzi kolumn */}
      <div className="bg-slate-900/90 border-b border-slate-800 px-6 py-2 flex items-center justify-between gap-4 shrink-0">
        <div className="flex items-center gap-2 overflow-x-auto py-0.5">
          {fileId ? (
            <>
              <span className="text-[11px] font-semibold text-slate-400 shrink-0">
                Aktywna ramka <code className="text-brand-400">df</code> (
                {fileName} • {rowsCount?.toLocaleString()} wierszy) — kolumny:
              </span>
              {columns.map((col) => (
                <button
                  key={col}
                  type="button"
                  onClick={() => handleInsertColumn(col)}
                  className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-800 hover:bg-brand-900/50 text-slate-200 hover:text-brand-200 border border-slate-700 hover:border-brand-500/50 transition-colors shrink-0 cursor-pointer"
                  title={`Kliknij, aby wstawić "${col}" w miejscu kursora`}
                >
                  {col}
                </button>
              ))}
            </>
          ) : (
            <span className="text-[11px] text-amber-400/90">
              Brak wgranego zbioru danych — skrypt użyje przykładowych danych
              lub możesz wgrać plik CSV obok.
            </span>
          )}
        </div>

        <label className="text-[11px] font-semibold text-brand-400 hover:text-brand-300 cursor-pointer shrink-0">
          {uploadLoading ? "Wgrywanie..." : "📁 Wgraj CSV"}
          <input
            type="file"
            accept=".csv,.json,.ndjson,.jsonl"
            onChange={handleQuickUpload}
            disabled={uploadLoading}
            className="hidden"
          />
        </label>
      </div>

      {/* GŁÓWNY OBSZAR: MONACO EDITOR (GÓRA) + UCHWYT + KONSOLA (DÓŁ) */}
      <div
        ref={splitContainerRef}
        className={`flex-1 flex flex-col min-h-0 overflow-hidden ${isResizing ? "select-none cursor-row-resize" : ""
          }`}
      >
        {/* Sekcja Edytora Monaco */}
        <div
          className={`flex-1 flex flex-col min-h-0 overflow-hidden bg-[#1e1e1e] ${isResizing ? "pointer-events-none" : ""
            }`}
        >
          <div className="bg-slate-950/80 px-4 py-1.5 text-xs font-mono text-slate-400 border-b border-slate-800 flex justify-between items-center shrink-0">
            <span>script_worker.py</span>
            <span className="text-[11px] text-slate-500">
              Monaco Editor • Python 3.11 • Polars • Plotly
            </span>
          </div>
          <div className="flex-1 min-h-0">
            <Editor
              height="100%"
              language="python"
              theme={highContrast ? "hc-black" : "vs-dark"}
              value={code}
              onChange={(val) => setCode(val ?? "")}
              onMount={handleEditorDidMount}
              options={{
                fontSize: 13,
                fontFamily: "JetBrains Mono, Fira Code, Consolas, monospace",
                minimap: { enabled: false },
                scrollBeyondLastLine: false,
                automaticLayout: true,
                tabSize: 4,
                insertSpaces: true,
                wordWrap: "on",
                padding: { top: 12, bottom: 12 },
              }}
            />
          </div>
        </div>

        {/* Uchwyt do zmiany wysokości konsoli (dwuklik resetuje rozmiar) */}
        <div
          onMouseDown={handleResizeStart}
          onDoubleClick={() => setConsoleHeight(256)}
          title="Przeciągnij, aby zmienić wysokość konsoli (dwuklik resetuje)"
          className={`h-1.5 shrink-0 cursor-row-resize flex items-center justify-center transition-colors border-t border-slate-800 ${isResizing ? "bg-brand-500" : "bg-slate-900 hover:bg-brand-500/60"
            }`}
        >
          <div className="w-10 h-0.5 rounded-full bg-slate-600" />
        </div>

        {/* Dolny dok: Konsola wykonania */}
        <div
          style={{ height: `${consoleHeight}px` }}
          className="shrink-0 overflow-hidden"
        >
          <SandboxTerminal
            isRunning={isRunning}
            result={executionResult}
            activeTab={activeDockTab}
            onTabChange={setActiveDockTab}
            onClear={() => {
              setExecutionResult(null);
              setActiveDockTab("terminal");
            }}
          />
        </div>
      </div>
    </div>
  );
}
