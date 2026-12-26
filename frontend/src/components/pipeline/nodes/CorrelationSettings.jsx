import { useState } from "react";
import { analysisApi } from "../../../api/analysis";
import { useUpstreamDataset } from "../../../hooks/useUpstreamDataset";
import { AnalysisResult } from "./AnalysisResult";
import { ColumnPicker } from "./ColumnPicker";

const METHODS = [
  { value: "pearson", label: "Pearsona", hint: "zależność liniowa" },
  { value: "spearman", label: "Spearmana", hint: "zależność monotoniczna, odporna na odstające" },
];

export function CorrelationSettings({ node, connections, nodes, updateNodeData }) {
  const { fileId, numericColumns } = useUpstreamDataset(node, nodes, connections);

  // null oznacza wszystkie kolumny liczbowe
  const [selectedColumns, setSelectedColumns] = useState(node.data?.selectedColumns ?? null);
  const [method, setMethod] = useState(node.data?.method || "pearson");
  const [result, setResult] = useState(node.data?.result || null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  const changeColumns = (value) => {
    setSelectedColumns(value);
    updateNodeData?.(node.id, { selectedColumns: value });
  };

  const changeMethod = (value) => {
    setMethod(value);
    updateNodeData?.(node.id, { method: value });
  };

  const compute = async () => {
    if (selectedColumns !== null && selectedColumns.length < 2) {
      setErrorMsg("Zaznacz co najmniej dwie kolumny.");
      return;
    }

    setLoading(true);
    setErrorMsg(null);
    const request = { file_id: fileId, columns: selectedColumns, method };

    try {
      const data = await analysisApi.getCorrelation(request);
      setResult(data);
      // request: żądanie, z którego węzeł raportu przelicza tę sekcję
      updateNodeData?.(node.id, { result: data, request });
    } catch (error) {
      console.error("Błąd obliczania korelacji:", error);
      setErrorMsg(error.message || "Wystąpił błąd podczas komunikacji z serwerem.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      {!fileId ? (
        <div className="p-4 bg-red-50 text-red-600 rounded-lg border border-red-200 text-sm">
          <strong className="block mb-1">Brak danych na wejściu!</strong>
          Połącz wyjście węzła <strong>Import CSV</strong> (bezpośrednio lub przez
          transformacje) z wejściem tego węzła.
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <ColumnPicker
            label="Kolumny liczbowe do analizy:"
            columns={numericColumns}
            selected={selectedColumns}
            onChange={changeColumns}
          />

          <fieldset className="space-y-1">
            <legend className="text-sm font-semibold text-slate-700">Metoda korelacji:</legend>
            {METHODS.map(({ value, label, hint }) => (
              <label key={value} className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
                <input
                  type="radio"
                  name={`method-${node.id}`}
                  checked={method === value}
                  onChange={() => changeMethod(value)}
                  className="accent-teal-600"
                />
                {label}
                <span className="text-xs text-slate-500">({hint})</span>
              </label>
            ))}
          </fieldset>

          {errorMsg && (
            <div className="p-3 bg-red-50 text-red-700 text-xs rounded-lg border border-red-200">
              {errorMsg}
            </div>
          )}

          <button
            onClick={compute}
            disabled={loading}
            className="mt-1 w-full bg-teal-600 hover:bg-teal-700 active:bg-teal-800 disabled:bg-teal-300 text-white font-semibold py-2 rounded-lg transition-colors cursor-pointer disabled:cursor-not-allowed shadow-sm"
          >
            {loading ? "Obliczanie..." : "Oblicz korelacje"}
          </button>
        </div>
      )}

      {result && <AnalysisResult title="Korelacje" result={result} />}
    </div>
  );
}
