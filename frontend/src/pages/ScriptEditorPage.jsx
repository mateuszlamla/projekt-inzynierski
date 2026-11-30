import { useState, useRef, useEffect } from "react";
import Editor from "@monaco-editor/react";
import { useDatasetStore } from "../store/useDatasetStore";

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

export default function ScriptEditorPage() {
  const { fileId, fileName, columns, rowsCount, uploadFile } =
    useDatasetStore();

  const editorRef = useRef(null);
  const [monacoInstance, setMonacoInstance] = useState(null);
  const [isRunning, setIsRunning] = useState(false);
  const [uploadLoading, setUploadLoading] = useState(false);

  const [code, setCode] = useState(() =>
    buildTemplate(fileId, fileName, columns),
  );

  // Po zmianie aktywnego zbioru danych edytor aktualizuje szablon startowy
  const datasetKey = `${fileId}|${fileName}|${columns.join(",")}`;
  const [templateKey, setTemplateKey] = useState(datasetKey);
  if (templateKey !== datasetKey) {
    setTemplateKey(datasetKey);
    setCode(buildTemplate(fileId, fileName, columns));
  }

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

  const [stdout, setStdout] = useState(
    `[Sandbox Status]: Środowisko kontenerowe aktywne\n[Limity]: CPU: 1.0 core, Pamięć: 512 MB, Timeout: 8.0s, Sieć: Odcięta\nGotowy do wykonania kodu...`,
  );

  const handleRun = () => {
    setIsRunning(true);
    setStdout(
      (prev) => `${prev}\n\n>> [Podgląd roboczy — podpięcie API w Task 7.2]`,
    );
    setTimeout(() => {
      setIsRunning(false);
    }, 400);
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
              Limit: 512MB RAM • Timeout: 8s
            </span>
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
        </div>
      </div>

      {/* Pasek aktywnego zbioru i podpowiedzi kolumn */}
      <div className="bg-slate-900/90 border-b border-slate-800 px-6 py-2 flex items-center justify-between gap-4 shrink-0">
        <div className="flex items-center gap-2 overflow-x-auto py-0.5">
          {fileId ? (
            <>
              <span className="text-[11px] font-semibold text-slate-400 shrink-0">
                Aktywna ramka <code className="text-purple-400">df</code> (
                {fileName} • {rowsCount?.toLocaleString()} wierszy) — kolumny:
              </span>
              {columns.map((col) => (
                <button
                  key={col}
                  type="button"
                  onClick={() => handleInsertColumn(col)}
                  className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-800 hover:bg-purple-900/50 text-slate-200 hover:text-purple-200 border border-slate-700 hover:border-purple-500/50 transition-colors shrink-0 cursor-pointer"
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

        <label className="text-[11px] font-semibold text-purple-400 hover:text-purple-300 cursor-pointer shrink-0">
          {uploadLoading ? "Wgrywanie..." : "📁 Wgraj CSV"}
          <input
            type="file"
            accept=".csv"
            onChange={handleQuickUpload}
            disabled={uploadLoading}
            className="hidden"
          />
        </label>
      </div>

      {/* GŁÓWNY OBSZAR: MONACO EDITOR (GÓRA) + KONSOLA (DÓŁ) */}
      <div className="flex-1 flex flex-col min-h-0 overflow-hidden">
        {/* Sekcja Edytora Monaco */}
        <div className="flex-1 flex flex-col min-h-0 overflow-hidden bg-[#1e1e1e]">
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
              theme="vs-dark"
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

        {/* Dolny dok: Konsola wykonania (rozbudowa w Task 7.2 i 7.3) */}
        <div className="h-56 bg-slate-950 border-t border-slate-800 flex flex-col shrink-0 overflow-hidden">
          <div className="bg-slate-900/80 px-4 py-1.5 text-xs font-mono text-slate-400 border-b border-slate-800 flex justify-between items-center shrink-0">
            <span>TERMINAL / WYJŚCIE (stdout / stderr)</span>
            <button
              onClick={() => setStdout("")}
              className="text-[10px] text-slate-500 hover:text-slate-300 cursor-pointer"
            >
              Wyczyść
            </button>
          </div>
          <div className="flex-1 p-4 font-mono text-xs text-slate-200 overflow-auto whitespace-pre-wrap leading-relaxed">
            {stdout}
          </div>
        </div>
      </div>
    </div>
  );
}
