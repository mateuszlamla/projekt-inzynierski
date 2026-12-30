import { useState } from "react";
import { analysisApi } from "../../../api/analysis";
import { useAnalysisRun } from "../../../hooks/useAnalysisRun";
import { useUpstreamDataset } from "../../../hooks/useUpstreamDataset";
import { RadioField, SelectField } from "./AnalysisFields";
import { AnalysisPanel } from "./AnalysisPanel";
import { ColumnPicker } from "./ColumnPicker";

const COMPONENT_MODES = [
  { value: "auto", label: "Automatycznie", hint: "tyle, by wyjaśnić 80% zmienności" },
  { value: "manual", label: "Ręcznie", hint: "podajesz liczbę składowych" },
];

export function PCASettings({ node, connections, nodes, updateNodeData }) {
  const { fileId, numericColumns } = useUpstreamDataset(node, nodes, connections);
  const analysis = useAnalysisRun(node, updateNodeData, analysisApi.getPCA);
  // selectedColumns równe null oznacza wszystkie kolumny liczbowe
  const [form, setForm] = useState({
    selectedColumns: null,
    componentsMode: "auto",
    components: "2",
    standardize: true,
    ...node.data?.form,
  });

  const change = (changes) => {
    const next = { ...form, ...changes };
    setForm(next);
    updateNodeData?.(node.id, { form: next });
  };

  const selectedCount = (form.selectedColumns ?? numericColumns).length;
  const componentOptions = Array.from({ length: Math.min(selectedCount, 10) }, (_, i) =>
    String(i + 1),
  );

  const compute = () => {
    if (selectedCount < 2) {
      analysis.setErrorMsg("Zaznacz co najmniej dwie kolumny liczbowe.");
      return;
    }
    if (form.componentsMode === "manual" && !componentOptions.includes(form.components)) {
      analysis.setErrorMsg("Wybierz liczbę składowych.");
      return;
    }
    analysis.run({
      file_id: fileId,
      columns: form.selectedColumns,
      components: form.componentsMode === "auto" ? null : Number(form.components),
      standardize: form.standardize,
    });
  };

  return (
    <AnalysisPanel
      title="Analiza głównych składowych (PCA)"
      fileId={fileId}
      analysis={analysis}
      buttonLabel="Wyznacz składowe"
      onCompute={compute}
    >
      <ColumnPicker
        label="Kolumny liczbowe do analizy:"
        columns={numericColumns}
        selected={form.selectedColumns}
        onChange={(selectedColumns) => change({ selectedColumns })}
      />
      <RadioField
        label="Liczba składowych w tabeli ładunków:"
        name={`components-mode-${node.id}`}
        value={form.componentsMode}
        options={COMPONENT_MODES}
        onChange={(componentsMode) => change({ componentsMode })}
      />
      {form.componentsMode === "manual" && (
        <SelectField
          label="Liczba składowych:"
          value={form.components}
          options={componentOptions}
          placeholder="Wybierz liczbę..."
          onChange={(components) => change({ components })}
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
