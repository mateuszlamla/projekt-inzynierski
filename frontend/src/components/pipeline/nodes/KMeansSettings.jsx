import { useState } from "react";
import { analysisApi } from "../../../api/analysis";
import { useAnalysisRun } from "../../../hooks/useAnalysisRun";
import { useUpstreamDataset } from "../../../hooks/useUpstreamDataset";
import { RadioField, SelectField } from "./AnalysisFields";
import { AnalysisPanel } from "./AnalysisPanel";
import { ColumnPicker } from "./ColumnPicker";

const K_MODES = [
  { value: "auto", label: "Automatycznie", hint: "k od 2 do 8 o najwyższym silhouette" },
  { value: "manual", label: "Ręcznie", hint: "podajesz liczbę klastrów" },
];

const K_VALUES = ["2", "3", "4", "5", "6", "7", "8", "9", "10"];

export function KMeansSettings({ node, connections, nodes, updateNodeData }) {
  const { fileId, numericColumns } = useUpstreamDataset(node, nodes, connections);
  const analysis = useAnalysisRun(node, updateNodeData, analysisApi.getKMeans);
  // selectedColumns równe null oznacza wszystkie kolumny liczbowe
  const [form, setForm] = useState({
    selectedColumns: null,
    kMode: "auto",
    k: "3",
    standardize: true,
    ...node.data?.form,
  });

  const change = (changes) => {
    const next = { ...form, ...changes };
    setForm(next);
    updateNodeData?.(node.id, { form: next });
  };

  const compute = () => {
    if ((form.selectedColumns ?? numericColumns).length < 2) {
      analysis.setErrorMsg("Zaznacz co najmniej dwie kolumny liczbowe.");
      return;
    }
    if (form.kMode === "manual" && !form.k) {
      analysis.setErrorMsg("Wybierz liczbę klastrów.");
      return;
    }
    analysis.run({
      file_id: fileId,
      columns: form.selectedColumns,
      k: form.kMode === "auto" ? null : Number(form.k),
      standardize: form.standardize,
    });
  };

  return (
    <AnalysisPanel
      title="Klasteryzacja k-średnich"
      fileId={fileId}
      analysis={analysis}
      buttonLabel="Wyznacz klastry"
      onCompute={compute}
    >
      <ColumnPicker
        label="Kolumny liczbowe, według których grupować wiersze:"
        columns={numericColumns}
        selected={form.selectedColumns}
        onChange={(selectedColumns) => change({ selectedColumns })}
      />
      <RadioField
        label="Liczba klastrów:"
        name={`k-mode-${node.id}`}
        value={form.kMode}
        options={K_MODES}
        onChange={(kMode) => change({ kMode })}
      />
      {form.kMode === "manual" && (
        <SelectField
          label="Liczba klastrów k:"
          value={form.k}
          options={K_VALUES}
          placeholder="Wybierz liczbę..."
          onChange={(k) => change({ k })}
        />
      )}
      <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
        <input
          type="checkbox"
          checked={form.standardize}
          onChange={(e) => change({ standardize: e.target.checked })}
          className="accent-teal-600"
        />
        <span>Standaryzuj kolumny</span>
        <span className="text-xs text-slate-500">
          (zalecane, gdy kolumny mają różne jednostki)
        </span>
      </label>
    </AnalysisPanel>
  );
}
