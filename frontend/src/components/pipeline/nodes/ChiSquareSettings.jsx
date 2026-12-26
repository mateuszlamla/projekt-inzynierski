import { useState } from "react";
import { analysisApi } from "../../../api/analysis";
import { useAnalysisRun } from "../../../hooks/useAnalysisRun";
import { useUpstreamDataset } from "../../../hooks/useUpstreamDataset";
import { SelectField } from "./AnalysisFields";
import { AnalysisPanel } from "./AnalysisPanel";

export function ChiSquareSettings({ node, connections, nodes, updateNodeData }) {
  const { fileId, columns } = useUpstreamDataset(node, nodes, connections);
  const analysis = useAnalysisRun(node, updateNodeData, analysisApi.runChiSquare);
  const [colA, setColA] = useState(node.data?.colA || "");
  const [colB, setColB] = useState(node.data?.colB || "");

  const compute = () => {
    if (!colA || !colB) {
      analysis.setErrorMsg("Wybierz obie kolumny.");
      return;
    }
    analysis.run({ file_id: fileId, col_a: colA, col_b: colB });
  };

  return (
    <AnalysisPanel
      title="Test chi-kwadrat"
      fileId={fileId}
      analysis={analysis}
      buttonLabel="Wykonaj test"
      onCompute={compute}
    >
      <p className="text-xs text-slate-500">
        Sprawdza, czy dwie zmienne kategoryczne są od siebie zależne. Wybierz kolumny z niewielką
        liczbą różnych wartości.
      </p>
      <SelectField
        label="Pierwsza kolumna:"
        value={colA}
        options={columns}
        onChange={(value) => {
          setColA(value);
          updateNodeData?.(node.id, { colA: value });
        }}
      />
      <SelectField
        label="Druga kolumna:"
        value={colB}
        options={columns.filter((c) => c !== colA)}
        onChange={(value) => {
          setColB(value);
          updateNodeData?.(node.id, { colB: value });
        }}
      />
    </AnalysisPanel>
  );
}
