import { useRef, useState } from "react";
import { analysisApi } from "../../../api/analysis";
import { useAnalysisRun } from "../../../hooks/useAnalysisRun";
import { useUpstreamDataset } from "../../../hooks/useUpstreamDataset";
import { RadioField, SelectField } from "./AnalysisFields";
import { AnalysisPanel } from "./AnalysisPanel";

const VARIANTS = [
  { value: "independent", label: "Dwie grupy", hint: "np. cena aut z manualem i automatem" },
  { value: "paired", label: "Dwa pomiary", hint: "próby sparowane: te same obiekty, dwie kolumny" },
];

const EMPTY_FORM = {
  variant: "independent",
  valueCol: "",
  groupCol: "",
  groupA: "",
  groupB: "",
  colA: "",
  colB: "",
  // Wartości kolumny groupCol pobrane z serwera: [{ value, count }]
  groups: [],
  groupsTruncated: false,
};

export function TTestSettings({ node, connections, nodes, updateNodeData }) {
  const { fileId, columns, numericColumns } = useUpstreamDataset(node, nodes, connections);
  const analysis = useAnalysisRun(node, updateNodeData, analysisApi.runTTest);
  const [form, setForm] = useState({ ...EMPTY_FORM, ...node.data?.form });

  // Aktualny formularz dla odpowiedzi serwera, która przychodzi po późniejszych zmianach
  const formRef = useRef(form);
  const change = (changes) => {
    formRef.current = { ...formRef.current, ...changes };
    setForm(formRef.current);
    updateNodeData?.(node.id, { form: formRef.current });
  };

  const changeGroupColumn = async (groupCol) => {
    change({ groupCol, groupA: "", groupB: "", groups: [], groupsTruncated: false });
    analysis.setErrorMsg(null);
    if (!groupCol) return;
    try {
      const data = await analysisApi.getGroupValues({ file_id: fileId, column: groupCol });
      if (formRef.current.groupCol !== groupCol) return;
      // Domyślnie dwie najliczniejsze grupy
      const [first, second] = data.values;
      change({
        groups: data.values,
        groupsTruncated: data.truncated,
        groupA: first?.value ?? "",
        groupB: second?.value ?? "",
      });
    } catch (error) {
      if (formRef.current.groupCol === groupCol) {
        analysis.setErrorMsg(error.message || "Nie udało się pobrać wartości kolumny.");
      }
    }
  };

  const compute = () => {
    if (form.variant === "paired") {
      if (!form.colA || !form.colB) {
        analysis.setErrorMsg("Wybierz obie kolumny.");
        return;
      }
      analysis.run({ variant: "paired", file_id: fileId, col_a: form.colA, col_b: form.colB });
      return;
    }
    if (!form.valueCol || !form.groupCol || !form.groupA || !form.groupB) {
      analysis.setErrorMsg("Wybierz kolumnę wartości, kolumnę grupującą i dwie grupy.");
      return;
    }
    analysis.run({
      variant: "independent",
      file_id: fileId,
      value_col: form.valueCol,
      group_col: form.groupCol,
      group_a: form.groupA,
      group_b: form.groupB,
    });
  };

  const groupOptions = (other) =>
    form.groups
      .filter(({ value }) => value !== other)
      .map(({ value, count }) => ({ value, label: `${value} (N = ${count})` }));

  return (
    <AnalysisPanel
      title="Test t-Studenta"
      fileId={fileId}
      analysis={analysis}
      buttonLabel="Wykonaj test"
      onCompute={compute}
    >
      <RadioField
        label="Co porównujesz?"
        name={`variant-${node.id}`}
        value={form.variant}
        options={VARIANTS}
        onChange={(variant) => change({ variant })}
      />

      {form.variant === "independent" ? (
        <>
          <SelectField
            label="Porównywana wartość:"
            value={form.valueCol}
            options={numericColumns}
            onChange={(valueCol) => change({ valueCol })}
          />
          <SelectField
            label="Kolumna z grupami:"
            value={form.groupCol}
            options={columns.filter((c) => c !== form.valueCol)}
            onChange={changeGroupColumn}
          />
          {form.groups.length > 0 && (
            <div className="grid grid-cols-2 gap-3">
              <SelectField
                label="Grupa A:"
                placeholder="Wybierz grupę..."
                value={form.groupA}
                options={groupOptions(form.groupB)}
                onChange={(groupA) => change({ groupA })}
              />
              <SelectField
                label="Grupa B:"
                placeholder="Wybierz grupę..."
                value={form.groupB}
                options={groupOptions(form.groupA)}
                onChange={(groupB) => change({ groupB })}
              />
            </div>
          )}
          {form.groupsTruncated && (
            <p className="text-xs text-amber-700">
              Kolumna ma bardzo dużo wartości, na listach są tylko najczęstsze.
            </p>
          )}
        </>
      ) : (
        <>
          <SelectField
            label="Pierwszy pomiar:"
            value={form.colA}
            options={numericColumns}
            onChange={(colA) => change({ colA })}
          />
          <SelectField
            label="Drugi pomiar:"
            value={form.colB}
            options={numericColumns.filter((c) => c !== form.colA)}
            onChange={(colB) => change({ colB })}
          />
        </>
      )}
    </AnalysisPanel>
  );
}
