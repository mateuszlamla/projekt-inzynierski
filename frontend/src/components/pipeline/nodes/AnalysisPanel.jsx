import { AnalysisResult } from "./AnalysisResult";

/**
 * Układ okna analizy: komunikat o braku danych albo ustawienia (children) z przyciskiem
 * obliczania, a pod nimi wynik. `analysis` pochodzi z useAnalysisRun.
 */
export function AnalysisPanel({ title, fileId, analysis, buttonLabel, onCompute, children }) {
  const { result, loading, errorMsg } = analysis;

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
          {children}

          {errorMsg && (
            <div className="p-3 bg-red-50 text-red-700 text-xs rounded-lg border border-red-200">
              {errorMsg}
            </div>
          )}

          <button
            onClick={onCompute}
            disabled={loading}
            className="mt-1 w-full bg-teal-600 hover:bg-teal-700 active:bg-teal-800 disabled:bg-teal-300 text-white font-semibold py-2 rounded-lg transition-colors cursor-pointer disabled:cursor-not-allowed shadow-sm"
          >
            {loading ? "Obliczanie..." : buttonLabel}
          </button>
        </div>
      )}

      {result && <AnalysisResult title={title} result={result} />}
    </div>
  );
}
