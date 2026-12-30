import { useState } from "react";
import { PlotlyChart } from "../common/PlotlyChart";
import { useDatasetStore } from "../../store/useDatasetStore";
import { PinToDashboardModal } from "../dashboards/PinToDashboardModal";

const SANDBOX_HTML_CSP =
  "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'; form-action 'none'; base-uri 'none';\">";

function withSandboxCsp(rawHtml = "") {
  if (/<head[\s>]/i.test(rawHtml)) {
    return rawHtml.replace(/<head([\s>])/i, `<head$1${SANDBOX_HTML_CSP}`);
  }
  return `<!doctype html><html><head>${SANDBOX_HTML_CSP}</head><body>${rawHtml}</body></html>`;
}

function buildItemsList(result) {
  if (!result) return [];
  if (
    Array.isArray(result.output_objects) &&
    result.output_objects.length > 0
  ) {
    return result.output_objects;
  }
  const fallback = [];
  if (result.chart_data) {
    fallback.push({ kind: "chart", name: "fig", data: result.chart_data });
  }
  if (result.table_data) {
    fallback.push({
      kind: "table",
      name: result.table_data.var_name || "df",
      data: result.table_data,
    });
  }
  return fallback;
}

export function SandboxOutputPreview({ isRunning, result }) {
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [prevResult, setPrevResult] = useState(result);
  const fileId = useDatasetStore((s) => s.fileId);
  const [isPinOpen, setIsPinOpen] = useState(false);

  if (prevResult !== result) {
    setPrevResult(result);
    setSelectedIndex(0);
  }

  if (isRunning) {
    return (
      <div className="flex-1 flex items-center justify-center bg-slate-950 text-slate-400 text-xs font-mono">
        Generowanie obiektów wyjściowych w kontenerze...
      </div>
    );
  }

  const items = buildItemsList(result);

  if (items.length === 0) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center bg-slate-950 text-slate-500 text-xs p-6 text-center gap-1.5">
        <span className="text-slate-400 font-semibold">
          Brak wygenerowanych wykresów lub przekształconych tabel
        </span>
        <span className="font-mono text-[11px]">
          Utwórz w skrypcie obiekty wykresów (np.{" "}
          <code className="text-brand-400">fig = go.Figure(...)</code>) lub
          ramki Polars (np.{" "}
          <code className="text-emerald-400">tabela_1 = df.head(10)</code>,{" "}
          <code className="text-emerald-400">tabela_2 = df.null_count()</code>).
        </span>
      </div>
    );
  }

  const safeIdx = selectedIndex < items.length ? selectedIndex : 0;
  const activeItem = items[safeIdx];
  const chartData = activeItem.kind === "chart" ? activeItem.data : null;
  const tableData = activeItem.kind === "table" ? activeItem.data : null;

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-slate-950 overflow-hidden">
      {/* Pasek wyboru obiektu wyjściowego (wszystkie wykresy i ramki DataFrame) */}
      <div className="px-4 py-1.5 bg-slate-900/60 border-b border-slate-800 flex items-center gap-2 overflow-x-auto shrink-0">
        <span className="text-[11px] text-slate-400 shrink-0">
          Obiekt ({items.length}):
        </span>
        {items.map((item, index) => {
          const isSelected = index === safeIdx;
          const isChart = item.kind === "chart";
          const dims =
            !isChart && item.data
              ? ` (${item.data.total_rows}×${item.data.total_cols})`
              : "";

          return (
            <button
              key={`${item.kind}-${item.name}-${index}`}
              type="button"
              onClick={() => setSelectedIndex(index)}
              className={`text-[11px] font-mono px-2.5 py-0.5 rounded font-medium cursor-pointer transition-colors shrink-0 border ${isSelected
                ? isChart
                  ? "bg-brand text-on-brand border-brand-500"
                  : "bg-emerald-600 text-white border-emerald-500"
                : "bg-slate-800/80 text-slate-300 border-slate-700 hover:bg-slate-700"
                }`}
            >
              {isChart ? "📊 " : "📋 "}
              {item.name}
              {dims}
            </button>
          );
        })}
        {chartData && !chartData.format && (
          <button
            type="button"
            onClick={() => setIsPinOpen(true)}
            className="ml-auto text-[11px] font-semibold px-2.5 py-0.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white cursor-pointer shrink-0 transition-colors"
            title="Przypnij wygenerowany wykres Plotly do Dashboardu"
          >
            📌 Przypnij do Dashboardu
          </button>
        )}
      </div>

      {/* Podgląd wybranego wykresu */}
      {chartData && (
        <div className="flex-1 min-h-0 p-3 overflow-auto flex items-center justify-center bg-slate-950">
          {chartData.format === "png" ? (
            <img
              src={`data:image/png;base64,${chartData.image_base64}`}
              alt={`Wykres ${activeItem.name}`}
              className="max-h-full max-w-full object-contain rounded-lg bg-paper p-2 shadow"
            />
          ) : chartData.format === "html" ? (
            <iframe
              title={`Podgląd ${activeItem.name}`}
              srcDoc={withSandboxCsp(chartData.html)}
              sandbox="allow-scripts"
              referrerPolicy="no-referrer"
              className="w-full h-full border-0 rounded-lg bg-paper"
            />
          ) : (
            <div className="w-full h-full bg-white rounded-lg p-2 overflow-hidden">
              <PlotlyChart
                data={chartData.data || []}
                layout={{
                  ...(chartData.layout || {}),
                  autosize: true,
                  margin: { l: 50, r: 30, t: 40, b: 45 },
                }}
                style={{ width: "100%", height: "100%", minHeight: "180px" }}
              />
            </div>
          )}
        </div>
      )}

      {/* Podgląd wybranej tabeli */}
      {tableData && (
        <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
          <div className="px-4 py-1.5 bg-slate-900/40 border-b border-slate-800 flex items-center justify-between text-[11px] text-slate-400 font-mono shrink-0">
            <span>
              Zmienna:{" "}
              <strong className="text-emerald-400">{tableData.var_name}</strong>{" "}
              • Wymiary:{" "}
              <strong className="text-slate-200">
                {tableData.total_rows?.toLocaleString()} ×{" "}
                {tableData.total_cols}
              </strong>
            </span>
            {tableData.total_rows > (tableData.rows?.length || 0) && (
              <span className="text-slate-500">
                Pokazano pierwsze {tableData.rows.length} wierszy
              </span>
            )}
          </div>

          <div className="flex-1 overflow-auto">
            <table className="w-full text-left border-collapse text-xs font-mono">
              <thead className="sticky top-0 bg-slate-900 text-slate-300 border-b border-slate-800 z-10">
                <tr>
                  <th className="px-3 py-2 text-[10px] text-slate-500 font-semibold border-r border-slate-800 w-10">
                    #
                  </th>
                  {tableData.columns?.map((col) => (
                    <th
                      key={col}
                      className="px-3 py-2 font-semibold border-r border-slate-800/60 whitespace-nowrap"
                    >
                      <div>{col}</div>
                      {tableData.dtypes?.[col] && (
                        <div className="text-[10px] font-normal text-slate-500">
                          {tableData.dtypes[col]}
                        </div>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-200">
                {tableData.rows?.map((row, idx) => (
                  <tr key={idx} className="hover:bg-slate-900/50">
                    <td className="px-3 py-1.5 text-[10px] text-slate-500 border-r border-slate-800">
                      {idx + 1}
                    </td>
                    {tableData.columns?.map((col) => {
                      const val = row[col];
                      return (
                        <td
                          key={col}
                          className="px-3 py-1.5 border-r border-slate-800/40 whitespace-nowrap max-w-xs truncate"
                        >
                          {val === null || val === undefined ? (
                            <span className="text-slate-600 italic">null</span>
                          ) : (
                            String(val)
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {isPinOpen && chartData && (
        <PinToDashboardModal
          isOpen={isPinOpen}
          onClose={() => setIsPinOpen(false)}
          defaultTitle={
            chartData.layout?.title?.text ||
            (typeof chartData.layout?.title === "string"
              ? chartData.layout.title
              : `Sandbox: ${activeItem.name}`)
          }
          fileId={fileId}
          sandboxChart={{
            name: activeItem.name,
            data: chartData.data || [],
            layout: chartData.layout || {},
          }}
        />
      )}
    </div>
  );
}
