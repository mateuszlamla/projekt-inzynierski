import { useState } from "react";
import { analysisApi } from "../../../api/analysis";
import { useAnalysisRun } from "../../../hooks/useAnalysisRun";
import { useUpstreamDataset } from "../../../hooks/useUpstreamDataset";
import { RadioField } from "./AnalysisFields";
import { AnalysisPanel } from "./AnalysisPanel";
import { ColumnPicker } from "./ColumnPicker";

const METHODS = [
  { value: "pearson", label: "Pearsona", hint: "zależność liniowa" },
  { value: "spearman", label: "Spearmana", hint: "zależność monotoniczna, odporna na odstające" },
];

export function CorrelationSettings({ node, connections, nodes, updateNodeData }) {
  const { fileId, numericColumns } = useUpstreamDataset(node, nodes, connections);
  const analysis = useAnalysisRun(node, updateNodeData, analysisApi.getCorrelation);

  // null oznacza wszystkie kolumny liczbowe
  const [selectedColumns, setSelectedColumns] = useState(node.data?.selectedColumns ?? null);
  const [method, setMethod] = useState(node.data?.method || "pearson");

  const changeColumns = (value) => {
    setSelectedColumns(value);
    updateNodeData?.(node.id, { selectedColumns: value });
  };

  const changeMethod = (value) => {
    setMethod(value);
    updateNodeData?.(node.id, { method: value });
  };

  const compute = () => {
    if (selectedColumns !== null && selectedColumns.length < 2) {
      analysis.setErrorMsg("Zaznacz co najmniej dwie kolumny.");
      return;
    }
    analysis.run({ file_id: fileId, columns: selectedColumns, method });
  };

  return (
    <AnalysisPanel
      title="Korelacje"
      fileId={fileId}
      analysis={analysis}
      buttonLabel="Oblicz korelacje"
      onCompute={compute}
    >
      <ColumnPicker
        label="Kolumny liczbowe do analizy:"
        columns={numericColumns}
        selected={selectedColumns}
        onChange={changeColumns}
      />
      <RadioField
        label="Metoda korelacji:"
        name={`method-${node.id}`}
        value={method}
        options={METHODS}
        onChange={changeMethod}
      />
    </AnalysisPanel>
  );
}
