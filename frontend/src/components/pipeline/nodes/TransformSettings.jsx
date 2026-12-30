import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { pipelineApi } from "../../../api/pipeline";
import { findInputNodes, isOutdated } from "../../../hooks/useUpstreamDataset";
import { rowsLabel } from "../../../utils/rowsLabel";
import { useDatasetStore } from "../../../store/useDatasetStore";
import { usePipelineStore } from "../../../store/usePipelineStore";
import { applyReplaced } from "../../../utils/pipelineGraph";
import { DataTable } from "../../common/DataTable";
import { ColumnPicker } from "./ColumnPicker";

const FILTER_OPERATORS = [
  ["eq", "równe"],
  ["neq", "różne od"],
  ["gt", "większe niż"],
  ["gte", "większe lub równe"],
  ["lt", "mniejsze niż"],
  ["lte", "mniejsze lub równe"],
  ["contains", "zawiera tekst"],
  ["in", "jest na liście"],
  ["not_in", "nie jest na liście"],
  ["is_null", "jest puste"],
  ["not_null", "nie jest puste"],
];

const FILL_STRATEGIES = [
  ["constant", "stałą wartością"],
  ["mean", "średnią"],
  ["median", "medianą"],
  ["mode", "najczęstszą wartością"],
  ["drop", "usuń wiersze z brakami"],
];

const inputClass =
  "w-full px-3 py-2 border border-slate-300 rounded-lg bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500";

function Select({ label, value, options, onChange }) {
  return (
    <label className="block space-y-1">
      <span className="text-sm font-semibold text-slate-700">{label}</span>
      <select className={inputClass} value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

const columnOptions = (columns) => [["", "— wybierz —"], ...columns.map((c) => [c, c])];

/** Pola formularza zależne od rodzaju węzła. */
function Fields({ type, params, set, columns, rightColumns }) {
  if (type === "filter") {
    const needsValue = !["is_null", "not_null"].includes(params.operator ?? "eq");
    return (
      <>
        <Select label="Kolumna" value={params.column ?? ""} options={columnOptions(columns)} onChange={(v) => set({ column: v })} />
        <Select label="Warunek" value={params.operator ?? "eq"} options={FILTER_OPERATORS} onChange={(v) => set({ operator: v })} />
        {needsValue && (
          <label className="block space-y-1">
            <span className="text-sm font-semibold text-slate-700">
              Wartość {["in", "not_in"].includes(params.operator) && "(rozdzielone średnikami)"}
            </span>
            <input className={inputClass} value={params.value ?? ""} onChange={(e) => set({ value: e.target.value })} />
          </label>
        )}
      </>
    );
  }

  if (type === "drop_duplicates") {
    return (
      <ColumnPicker
        label="Porównuj po kolumnach"
        columns={columns}
        selected={params.columns ?? null}
        onChange={(v) => set({ columns: v })}
      />
    );
  }

  if (type === "fill_null") {
    const strategy = params.strategy ?? "constant";
    return (
      <>
        <Select label="Jak potraktować braki" value={strategy} options={FILL_STRATEGIES} onChange={(v) => set({ strategy: v })} />
        <Select
          label={strategy === "drop" ? "Kolumna (puste = dowolna)" : "Kolumna"}
          value={params.column ?? ""}
          options={columnOptions(columns)}
          onChange={(v) => set({ column: v })}
        />
        {strategy === "constant" && (
          <label className="block space-y-1">
            <span className="text-sm font-semibold text-slate-700">Wartość</span>
            <input className={inputClass} value={params.value ?? ""} onChange={(e) => set({ value: e.target.value })} />
          </label>
        )}
      </>
    );
  }

  if (type === "cast") {
    const types = [["Int64", "liczba całkowita"], ["Float64", "liczba dziesiętna"], ["String", "tekst"], ["Boolean", "tak/nie"]];
    return (
      <>
        <Select label="Kolumna" value={params.column ?? ""} options={columnOptions(columns)} onChange={(v) => set({ column: v })} />
        <Select label="Nowy typ" value={params.target_type ?? "Float64"} options={types} onChange={(v) => set({ target_type: v })} />
      </>
    );
  }

  const joins = [["inner", "inner: tylko dopasowane"], ["left", "left: wszystkie z lewej"], ["outer", "outer: wszystkie z obu"]];
  return (
    <>
      <p className="text-xs text-slate-500">Górne wejście to lewa tabela, dolne to prawa.</p>
      <Select label="Klucz w lewej tabeli" value={params.left_on ?? ""} options={columnOptions(columns)} onChange={(v) => set({ left_on: v })} />
      <Select label="Klucz w prawej tabeli" value={params.right_on ?? ""} options={columnOptions(rightColumns)} onChange={(v) => set({ right_on: v })} />
      <Select label="Typ złączenia" value={params.how ?? "inner"} options={joins} onChange={(v) => set({ how: v })} />
    </>
  );
}

/** Zamienia stan formularza na operację backendu. */
function toOperation(type, params) {
  if (type === "filter") return ["filter", { operator: "eq", ...params }];
  if (type === "cast") return ["cast", { target_type: "Float64", ...params }];
  if (type === "combine") return ["join", { how: "inner", ...params }];
  if (type === "fill_null") {
    if (params.strategy === "drop") {
      return ["drop_nulls", { columns: params.column ? [params.column] : [] }];
    }
    return ["fill_null", { strategy: "constant", ...params }];
  }
  return [type, params];
}

export function TransformSettings({ node, nodes, connections, updateNodeData }) {
  const navigate = useNavigate();
  const [params, setParams] = useState(node.data?.params ?? {});
  const [busy, setBusy] = useState(false);
  const [code, setCode] = useState(null);
  const [preview, setPreview] = useState(false);
  // Po ponownym zastosowaniu file_id się nie zmienia, więc tabelę odświeża licznik
  const [runs, setRuns] = useState(0);
  // Zapis od razu w węźle: zamknięcie okna nie gubi niezastosowanych ustawień
  const set = (patch) => {
    const next = { ...params, ...patch };
    setParams(next);
    updateNodeData(node.id, { params: next, error: null });
  };

  const inputs = findInputNodes(node, nodes, connections);
  const ready = inputs.every((input) => input?.data?.fileId);
  const inputIds = inputs.map((input) => input?.data?.fileId);
  const stale = isOutdated(node, nodes, connections);
  const changed =
    node.data?.fileId && JSON.stringify(params) !== JSON.stringify(node.data.appliedParams);

  const apply = async () => {
    setBusy(true);
    setCode(null);
    try {
      const [type, operationParams] = toOperation(node.type, params);
      const canvasIds = nodes.map((n) => n.data?.fileId).filter(Boolean);
      const result = await pipelineApi.transform(
        type,
        operationParams,
        inputIds,
        node.data?.fileId,
        canvasIds,
      );
      usePipelineStore.getState().setNodes((current) => applyReplaced(current, result.replaced));
      updateNodeData(node.id, {
        fileId: result.file_id,
        params,
        appliedParams: params,
        inputs: inputIds,
        error: null,
      });
      // Węzły zależne przeliczyły się na serwerze, więc odświeżamy wszystkie
      const datasets = await useDatasetStore.getState().fetchDatasets();
      usePipelineStore.getState().syncDatasets(datasets);
      setRuns((n) => n + 1);
    } catch (error) {
      const message = typeof error.message === "string" ? error.message : "Nie udało się wykonać operacji";
      updateNodeData(node.id, { params, error: message });
    } finally {
      setBusy(false);
    }
  };

  const showCode = async () => setCode(await pipelineApi.getCode(node.data.fileId));

  const openInSandbox = async () => {
    await useDatasetStore.getState().selectDataset(code.root_id);
    navigate("/script-editor", { state: { initialCode: code.code, sourceChartTitle: node.label } });
  };

  if (!ready) {
    return (
      <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-sm text-amber-800">
        {node.inputs > 1
          ? "Podłącz oba wejścia do węzłów z danymi."
          : "Podłącz wejście do węzła z załadowanymi danymi."}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <Fields
        type={node.type}
        params={params}
        set={set}
        columns={inputs[0].data.columns ?? []}
        rightColumns={inputs[1]?.data.columns ?? []}
      />
      {stale && (
        <p className="text-xs text-amber-700 bg-amber-50 rounded-lg p-2">
          Wejście węzła się zmieniło. Kliknij „Zastosuj”, żeby przeliczyć.
        </p>
      )}
      {changed && !stale && (
        <p className="text-xs text-amber-700 bg-amber-50 rounded-lg p-2">
          Masz niezastosowane zmiany. Wynik pochodzi z poprzednich ustawień.
        </p>
      )}
      <button
        onClick={apply}
        disabled={busy}
        className="w-full bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white text-sm font-medium py-2 rounded-lg cursor-pointer"
      >
        {busy ? "Przetwarzanie..." : "Zastosuj"}
      </button>
      {node.data?.error && <p className="text-xs text-rose-600 font-medium">{node.data.error}</p>}
      {node.data?.warnings?.map((warning) => (
        <p key={warning} className="text-xs text-amber-700 bg-amber-50 rounded-lg p-2">
          {warning}
        </p>
      ))}
      {node.data?.fileId && !node.data.error && !stale && (
        <>
          <p className="text-xs text-emerald-700">
            Wynik: {rowsLabel(node.data.rowsCount ?? 0)}
          </p>
          <div className="flex gap-2">
            <button onClick={() => setPreview((open) => !open)} className="text-xs text-slate-700 hover:underline cursor-pointer">
              {preview ? "Ukryj dane" : "Pokaż dane"}
            </button>
            <button onClick={showCode} className="text-xs text-blue-700 hover:underline cursor-pointer">
              Pokaż kod
            </button>
            {code?.root_id && (
              <button onClick={openInSandbox} className="text-xs text-purple-700 hover:underline cursor-pointer">
                Otwórz w Sandboxie
              </button>
            )}
          </div>
          {preview && <DataTable key={runs} fileId={node.data.fileId} />}
          {code && (
            <pre className="text-[11px] bg-slate-900 text-slate-100 rounded-lg p-3 overflow-auto max-h-48 select-text">
              {code.code}
            </pre>
          )}
        </>
      )}
    </div>
  );
}
