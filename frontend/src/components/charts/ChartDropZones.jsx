import { useState } from "react";
import { useChartStore } from "../../store/useChartStore";

export function ChartDropZones({
  effX,
  effY,
  effColor,
  effSize,
  fileId,
  isLoading,
  isSuggesting,
  onGenerate,
  onGetSuggestions,
}) {
  const { xAxis, yAxis, aggregation, setAxis, updateConfig } = useChartStore();
  const [activeDropZone, setActiveDropZone] = useState(null);

  const handleDragOver = (e, zoneKey) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
    if (activeDropZone !== zoneKey) {
      setActiveDropZone(zoneKey);
    }
  };

  const handleDragLeave = (zoneKey) => {
    if (activeDropZone === zoneKey) {
      setActiveDropZone(null);
    }
  };

  const handleDrop = (e, axisKey) => {
    e.preventDefault();
    setActiveDropZone(null);
    const colName = e.dataTransfer.getData("text/plain");
    if (colName) {
      setAxis(axisKey, colName);
    }
  };

  return (
    <div className="p-4 bg-white border-b border-slate-200 grid grid-cols-5 gap-3 shrink-0 shadow-xs">
      {/* OŚ X */}
      <div
        onDragOver={(e) => handleDragOver(e, "xAxis")}
        onDragLeave={() => handleDragLeave("xAxis")}
        onDrop={(e) => handleDrop(e, "xAxis")}
        className={`border-2 border-dashed rounded-xl p-3 flex flex-col justify-between transition-all ${activeDropZone === "xAxis"
            ? "border-purple-500 bg-purple-100/70 ring-2 ring-purple-300 scale-[1.01]"
            : "border-purple-200 bg-purple-50/40"
          }`}
      >
        <span className="text-[11px] font-bold uppercase tracking-wider text-purple-700">
          Oś X (Wymiar)
        </span>
        <div className="mt-2 flex items-center justify-between bg-white border border-purple-200 px-2.5 py-1.5 rounded-lg shadow-xs">
          <span className="text-xs font-semibold text-purple-900 truncate">
            {effX}
          </span>
          {xAxis && (
            <button
              onClick={() => setAxis("xAxis", "")}
              className="text-slate-400 hover:text-slate-600 text-xs ml-1 cursor-pointer font-bold"
              title="Wyczyść ręczny wybór"
            >
              ×
            </button>
          )}
        </div>
      </div>

      {/* OŚ Y */}
      <div
        onDragOver={(e) => handleDragOver(e, "yAxis")}
        onDragLeave={() => handleDragLeave("yAxis")}
        onDrop={(e) => handleDrop(e, "yAxis")}
        className={`border-2 border-dashed rounded-xl p-3 flex flex-col justify-between transition-all ${activeDropZone === "yAxis"
            ? "border-blue-500 bg-blue-100/70 ring-2 ring-blue-300 scale-[1.01]"
            : "border-blue-200 bg-blue-50/40"
          }`}
      >
        <div className="flex items-center justify-between gap-1">
          <span className="text-[11px] font-bold uppercase tracking-wider text-blue-700 truncate">
            Oś Y (Miara)
          </span>
          <select
            value={aggregation}
            onChange={(e) => updateConfig({ aggregation: e.target.value })}
            className="text-[10px] font-bold bg-blue-100 text-blue-700 px-1.5 py-0.5 rounded cursor-pointer border border-blue-200 outline-none"
          >
            <option value="sum">SUMA</option>
            <option value="mean">ŚREDNIA</option>
            <option value="count">LICZNOŚĆ</option>
            <option value="min">MIN</option>
            <option value="max">MAX</option>
            <option value="median">MEDIANA</option>
          </select>
        </div>
        <div className="mt-2 flex items-center justify-between bg-white border border-blue-200 px-2.5 py-1.5 rounded-lg shadow-xs">
          <span className="text-xs font-semibold text-blue-900 truncate">
            {effY}
          </span>
          {yAxis && (
            <button
              onClick={() => setAxis("yAxis", "")}
              className="text-slate-400 hover:text-slate-600 text-xs ml-1 cursor-pointer font-bold"
              title="Wyczyść ręczny wybór"
            >
              ×
            </button>
          )}
        </div>
      </div>

      {/* KOLOR / GRUPA */}
      <div
        onDragOver={(e) => handleDragOver(e, "color")}
        onDragLeave={() => handleDragLeave("color")}
        onDrop={(e) => handleDrop(e, "color")}
        className={`border-2 border-dashed rounded-xl p-3 flex flex-col justify-between transition-all ${activeDropZone === "color"
            ? "border-emerald-500 bg-emerald-100/70 ring-2 ring-emerald-300 scale-[1.01]"
            : "border-emerald-200 bg-emerald-50/40"
          }`}
      >
        <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-700">
          Kolor / Grupa
        </span>
        <div className="mt-2 flex items-center justify-between bg-white border border-emerald-200 px-2.5 py-1.5 rounded-lg shadow-xs">
          <span
            className={`text-xs font-semibold truncate ${effColor ? "text-emerald-900" : "text-slate-400 italic"
              }`}
          >
            {effColor || "Upuść kolumnę..."}
          </span>
          {effColor && (
            <button
              onClick={() => setAxis("color", "")}
              className="text-slate-400 hover:text-slate-600 text-xs ml-1 cursor-pointer font-bold"
              title="Usuń grupowanie"
            >
              ×
            </button>
          )}
        </div>
      </div>

      {/* ROZMIAR (SIZE) */}
      <div
        onDragOver={(e) => handleDragOver(e, "size")}
        onDragLeave={() => handleDragLeave("size")}
        onDrop={(e) => handleDrop(e, "size")}
        className={`border-2 border-dashed rounded-xl p-3 flex flex-col justify-between transition-all ${activeDropZone === "size"
            ? "border-amber-500 bg-amber-100/70 ring-2 ring-amber-300 scale-[1.01]"
            : "border-amber-200 bg-amber-50/40"
          }`}
      >
        <span className="text-[11px] font-bold uppercase tracking-wider text-amber-700">
          Rozmiar (Size)
        </span>
        <div className="mt-2 flex items-center justify-between bg-white border border-amber-200 px-2.5 py-1.5 rounded-lg shadow-xs">
          <span
            className={`text-xs font-semibold truncate ${effSize ? "text-amber-900" : "text-slate-400 italic"
              }`}
          >
            {effSize || "Upuść miarę..."}
          </span>
          {effSize && (
            <button
              onClick={() => setAxis("size", "")}
              className="text-slate-400 hover:text-slate-600 text-xs ml-1 cursor-pointer font-bold"
              title="Usuń kodowanie rozmiaru"
            >
              ×
            </button>
          )}
        </div>
      </div>

      {/* PRZYCISKI AKCJI */}
      <div className="flex flex-col justify-end gap-2">
        <button
          onClick={onGetSuggestions}
          disabled={isSuggesting || !fileId}
          className="w-full h-8 bg-amber-500 hover:bg-amber-600 disabled:opacity-50 text-white font-bold text-[11px] rounded-lg shadow-xs transition-all flex items-center justify-center gap-1.5 cursor-pointer"
          title="Inteligentna analiza typów kolumn i dobór optymalnego wykresu"
        >
          <span>🪄</span>{" "}
          {isSuggesting ? "Analizowanie..." : "Sugeruj wykres"}
        </button>
        <button
          onClick={onGenerate}
          disabled={isLoading || !fileId}
          className="w-full h-8 bg-gradient-to-r from-brand-accent to-brand hover:from-brand-accent-hover hover:to-brand-hover disabled:opacity-50 text-on-brand font-bold text-[11px] rounded-lg shadow-md shadow-brand-500/20 transition-all flex items-center justify-center gap-1.5 cursor-pointer"
        >
          <span>⚡</span>{" "}
          {isLoading ? "Generowanie..." : "Generuj z Backend"}
        </button>
      </div>
    </div>
  );
}