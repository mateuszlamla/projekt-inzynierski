import { useState } from "react";
import { analysisApi } from "../../../api/analysis";
import { useAnalysisRun } from "../../../hooks/useAnalysisRun";
import { useUpstreamDataset } from "../../../hooks/useUpstreamDataset";
import { RadioField } from "./AnalysisFields";
import { AnalysisPanel } from "./AnalysisPanel";
import { ColumnPicker } from "./ColumnPicker";

const METHODS = [
  { value: "iqr", label: "IQR", hint: "na kwartylach, dobra także dla skośnych rozkładów" },
  { value: "zscore", label: "Z-score", hint: "odległość od średniej, dla rozkładów zbliżonych do normalnego" },
];

const THRESHOLDS = {
  iqr: { initial: "1.5", label: "Próg (wielokrotność rozstępu ćwiartkowego):" },
  zscore: { initial: "3", label: "Próg (liczba odchyleń standardowych):" },
};

export function OutliersSettings({ node, connections, nodes, updateNodeData }) {
  const { fileId, numericColumns } = useUpstreamDataset(node, nodes, connections);
  const analysis = useAnalysisRun(node, updateNodeData, analysisApi.getOutliers);
  // selectedColumns równe null oznacza wszystkie kolumny liczbowe
  const [form, setForm] = useState({
    selectedColumns: null,
    method: "iqr",
    threshold: THRESHOLDS.iqr.initial,
    ...node.data?.form,
  });

  const change = (changes) => {
    const next = { ...form, ...changes };
    setForm(next);
    updateNodeData?.(node.id, { form: next });
  };

  const compute = () => {
    const threshold = Number(form.threshold);
    if (form.selectedColumns?.length === 0) {
      analysis.setErrorMsg("Zaznacz co najmniej jedną kolumnę.");
      return;
    }
    if (!(threshold > 0 && threshold <= 100)) {
      analysis.setErrorMsg("Próg musi być liczbą większą od 0 i nie większą niż 100.");
      return;
    }
    analysis.run({
      file_id: fileId,
      columns: form.selectedColumns,
      method: form.method,
      threshold,
    });
  };

  return (
    <AnalysisPanel
      title="Wartości odstające"
      fileId={fileId}
      analysis={analysis}
      buttonLabel="Znajdź wartości odstające"
      onCompute={compute}
    >
      <ColumnPicker
        label="Kolumny liczbowe do sprawdzenia:"
        columns={numericColumns}
        selected={form.selectedColumns}
        onChange={(selectedColumns) => change({ selectedColumns })}
      />
      <RadioField
        label="Metoda:"
        name={`method-${node.id}`}
        value={form.method}
        options={METHODS}
        onChange={(method) => change({ method, threshold: THRESHOLDS[method].initial })}
      />
      <label className="block space-y-1">
        <span className="block text-sm font-semibold text-slate-700">
          {THRESHOLDS[form.method].label}
        </span>
        <input
          type="number"
          min="0.1"
          max="100"
          step="0.1"
          value={form.threshold}
          onChange={(e) => change({ threshold: e.target.value })}
          className="w-32 px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 bg-white"
        />
      </label>
    </AnalysisPanel>
  );
}
