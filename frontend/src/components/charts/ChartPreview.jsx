import { PlotlyChart } from "../common/PlotlyChart";
import { useChartStore } from "../../store/useChartStore";
import { ChartSpecEditor } from "./ChartSpecEditor";

export function ChartPreview({
  activeTab,
  renderEngine,
  effX,
  effY,
  effColor,
  effSize,
  activeColumns,
  fileId,
  plotlyPlotData,
  plotlyLayout,
  interactionEvent,
  onClearInteraction,
  onPlotlyClick,
  onPlotlySelected,
}) {
  const {
    aggregation,
    title,
    theme,
    chartImage,
    summary,
    rawData,
    isLoading,
    error,
  } = useChartStore();

  const meta = fileId ? rawData?.meta : null;
  const isDark = theme === "dark";
  const isSplit = activeTab === "split";

  const visualCard = (
    <div
      className={`w-full h-full rounded-2xl p-6 shadow-sm flex flex-col items-center min-h-[460px] transition-all duration-200 ${isSplit ? "" : "max-w-5xl"
        } ${isDark
          ? "bg-slate-900 border border-slate-800 text-white"
          : "bg-white border border-slate-200 text-slate-800"
        }`}
    >
      <div className="w-full flex items-center justify-between border-b border-slate-100 pb-3 mb-4 gap-2">
        <div className="min-w-0">
          <h3
            className={`font-bold text-base truncate ${isDark ? "text-white" : "text-slate-800"
              }`}
          >
            {title || `${aggregation.toUpperCase()} ${effY} wg ${effX}`}
          </h3>
          <p className="text-xs text-slate-400 truncate">
            {renderEngine === "plotly"
              ? "Silnik Plotly.js — pełna interaktywność (zoom, pan, hover, box select)"
              : "Silnik Matplotlib — statyczny zrzut obrazu Base64 z serwera"}
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap justify-end shrink-0">
          {meta?.execution_time_ms !== undefined && (
            <span className="text-[11px] bg-emerald-500/15 text-emerald-600 border border-emerald-500/30 px-2.5 py-1 rounded-md font-mono font-semibold">
              ⚡ Polars: {meta.execution_time_ms} ms
            </span>
          )}
          {meta?.downsampling?.downsampled && (
            <span className="text-[11px] bg-blue-500/15 text-blue-600 border border-blue-500/30 px-2.5 py-1 rounded-md font-semibold">
              {meta.downsampling.algorithm === "uniform_hash" ? "Próbkowanie" : "LTTB"}:{" "}
              {meta.downsampling.original_points.toLocaleString()} →{" "}
              {meta.downsampling.points_count.toLocaleString()} pkt
            </span>
          )}
          {meta?.binning?.binned && (
            <span className="text-[11px] bg-amber-500/15 text-amber-600 border border-amber-500/30 px-2.5 py-1 rounded-md font-semibold">
              Binning 2D: {meta.binning.original_points.toLocaleString()} →{" "}
              {meta.binning.points_count.toLocaleString()} koszyków
            </span>
          )}
          <span className="text-[11px] bg-slate-100 text-slate-600 px-2.5 py-1 rounded-md font-medium">
            {renderEngine === "plotly" ? "WebGL / SVG" : "PNG"}
          </span>
        </div>
      </div>

      {renderEngine === "plotly" ? (
        <div className="w-full flex-1 min-h-[380px]">
          <PlotlyChart
            data={plotlyPlotData}
            layout={plotlyLayout}
            onClick={onPlotlyClick}
            onSelected={onPlotlySelected}
            isLoading={isLoading}
          />
        </div>
      ) : chartImage ? (
        <div
          className={`w-full flex flex-col items-center transition-opacity ${
            isLoading ? "opacity-60" : "opacity-100"
          }`}
        >
          <img
            src={`data:image/png;base64,${chartImage}`}
            alt="Wygenerowany wykres"
            className="max-h-[380px] object-contain rounded-xl shadow-sm border border-slate-100"
          />
          {summary && (
            <div className="mt-4 flex gap-4 text-xs text-slate-600 bg-slate-50 px-4 py-2 rounded-lg border border-slate-200">
              <span>
                Kategorie: <strong>{summary.categories_count}</strong>
              </span>
              <span>
                Suma: <strong>{summary.total_sum?.toLocaleString()}</strong>
              </span>
              <span>
                Średnia: <strong>{summary.mean?.toFixed(2)}</strong>
              </span>
            </div>
          )}
        </div>
      ) : isLoading ? (
        <div className="w-full h-72 flex flex-col items-center justify-center bg-slate-50 rounded-xl border border-dashed border-slate-200 text-center p-6">
          <span className="text-3xl mb-2 animate-pulse">⚡</span>
          <p className="text-sm font-semibold text-slate-700">
            Renderowanie wykresu Matplotlib (PNG)...
          </p>
        </div>
      ) : (
        <div className="w-full h-72 flex flex-col items-center justify-center bg-slate-50 rounded-xl border border-dashed border-slate-200 text-center p-6">
          <span className="text-3xl mb-2">📊</span>
          <p className="text-sm font-semibold text-slate-700">
            Brak wygenerowanego obrazu Matplotlib
          </p>
          <p className="text-xs text-slate-400 mt-1 max-w-sm">
            Przełącz na silnik <strong>Plotly.js</strong> lub kliknij{" "}
            <strong>„Generuj z Backend”</strong>.
          </p>
        </div>
      )}
    </div>
  );

  return (
    <>
      {interactionEvent && (
        <div className="mx-6 mt-3 px-4 py-2 bg-brand-50 border border-brand-200 rounded-xl text-xs text-brand-800 flex items-center justify-between shadow-xs">
          <div className="flex items-center gap-2">
            <span className="text-brand-600 font-bold">
              🎯 Zdarzenie wykresu:
            </span>
            <span>{interactionEvent}</span>
          </div>
          <button
            onClick={onClearInteraction}
            className="text-brand-400 hover:text-brand-700 font-bold text-xs cursor-pointer"
          >
            Wyczyść
          </button>
        </div>
      )}

      {error && (
        <div className="mx-6 mt-3 p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 font-medium">
          {error}
        </div>
      )}

      <div className="flex-1 p-6 overflow-y-auto flex items-stretch justify-center">
        {activeTab === "visual" ? (
          <div className="w-full flex items-center justify-center">
            {visualCard}
          </div>
        ) : activeTab === "split" ? (
          <div className="w-full grid grid-cols-1 xl:grid-cols-2 gap-4 items-stretch">
            <div className="min-w-0 flex">{visualCard}</div>
            <div className="min-w-0 flex">
              <ChartSpecEditor
                effX={effX}
                effY={effY}
                effColor={effColor}
                effSize={effSize}
                activeColumns={activeColumns}
              />
            </div>
          </div>
        ) : (
          <div className="w-full max-w-5xl flex">
            <ChartSpecEditor
              effX={effX}
              effY={effY}
              effColor={effColor}
              effSize={effSize}
              activeColumns={activeColumns}
            />
          </div>
        )}
      </div>
    </>
  );
}