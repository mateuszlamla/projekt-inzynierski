import { rowsLabel } from "../../../utils/rowsLabel";
import { useState } from "react";
import { datasetApi } from "../../../api/datasets";
import { useDatasetStore } from "../../../store/useDatasetStore";

export function CsvUploadSettings({ node, updateNodeData }) {
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);
  const [separator, setSeparator] = useState("auto");
  const [encoding, setEncoding] = useState("auto");
  const setGlobalDataset = useDatasetStore((s) => s.setDataset);

  const handleFileUpload = async (event) => {
    const input = event.target;
    const file = input.files[0];
    if (!file) return;

    setLoading(true);
    setErrorMsg(null);

    try {
      const data = await datasetApi.uploadCsv(file, { separator, encoding });

      // Aktualizacja stanu lokalnego węzła w pipelinie
      updateNodeData(node.id, {
        fileId: data.file_id,
        columns: data.columns,
        columnTypes: data.column_types,
        rowsCount: data.rows_count,
        status: `Załadowano: ${rowsLabel(data.rows_count)}`,
        warnings: data.warnings,
        error: null,
      });

      // Aktualizacja globalnego store'a dostępnego w całej aplikacji
      setGlobalDataset({
        fileId: data.file_id,
        fileName: data.file_name,
        columns: data.columns,
        columnTypes: data.column_types,
        rowsCount: data.rows_count,
      });
      useDatasetStore.getState().fetchDatasets();
    } catch (error) {
      console.error("Error uploading file:", error);
      setErrorMsg(error.message || "Błąd wgrywania pliku");
    } finally {
      setLoading(false);
      // Pozwala wybrać ten sam plik ponownie po zmianie separatora lub kodowania
      input.value = "";
    }
  };

  return (
    <div className="space-y-3">
      <h4 className="text-sm font-semibold text-slate-700">Wgraj plik CSV lub JSON</h4>
      <div className="grid grid-cols-2 gap-2 text-xs text-slate-600">
        <label className="space-y-1">
          <span>Separator (CSV)</span>
          <select
            value={separator}
            onChange={(e) => setSeparator(e.target.value)}
            className="w-full border border-slate-300 rounded-lg p-1.5 bg-white"
          >
            <option value="auto">Wykryj</option>
            <option value="comma">Przecinek (,)</option>
            <option value="semicolon">Średnik (;)</option>
            <option value="tab">Tabulator</option>
          </select>
        </label>
        <label className="space-y-1">
          <span>Kodowanie (CSV)</span>
          <select
            value={encoding}
            onChange={(e) => setEncoding(e.target.value)}
            className="w-full border border-slate-300 rounded-lg p-1.5 bg-white"
          >
            <option value="auto">Wykryj</option>
            <option value="utf-8">UTF-8</option>
            <option value="cp1250">Windows-1250</option>
          </select>
        </label>
      </div>
      <input
        type="file"
        accept=".csv,.json,.ndjson,.jsonl"
        onChange={handleFileUpload}
        disabled={loading}
        className="w-full text-xs text-slate-600 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-brand-50 file:text-brand-700 hover:file:bg-brand-100 cursor-pointer"
      />
      {loading && <p className="text-xs text-brand-600 animate-pulse">Wgrywanie i przetwarzanie pliku...</p>}
      {errorMsg && <p className="text-xs text-rose-600 font-medium">{errorMsg}</p>}
      {node.data?.warnings?.map((warning) => (
        <p key={warning} className="text-xs text-amber-700 bg-amber-50 rounded-lg p-2">
          {warning}
        </p>
      ))}
      {node.data?.columns && (
        <div className="p-2.5 bg-emerald-50 border border-emerald-200 rounded-lg text-xs text-emerald-800">
          <p className="font-semibold">{node.data.status}</p>
          <p className="text-slate-600 mt-1">
            Wykryte kolumny: <strong>{node.data.columns.join(", ")}</strong>
          </p>
        </div>
      )}
    </div>
  );
}
