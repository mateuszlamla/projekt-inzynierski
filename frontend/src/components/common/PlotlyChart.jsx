import { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

const BASE_CONFIG = {
  responsive: true,
  displayModeBar: true,
  displaylogo: false,
  modeBarButtonsToRemove: [
    "sendDataToCloud",
    "hoverClosestCartesian",
    "hoverCompareCartesian",
    "toggleSpikelines",
  ],
  toImageButtonOptions: {
    format: "png",
    filename: "wykres_dataflow",
    height: 700,
    width: 1000,
    scale: 2,
  },
};

const BASE_FONT = {
  family:
    "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
  size: 12,
  color: "#475569",
};

const BASE_AXIS = {
  gridcolor: "#e2e8f0",
  linecolor: "#cbd5e1",
  zerolinecolor: "#cbd5e1",
  tickfont: { size: 11, color: "#64748b" },
};

export function PlotlyChart({
  data = [],
  layout = {},
  config = {},
  onClick,
  onSelected,
  onHover,
  style = { width: "100%", height: "100%", minHeight: "360px" },
  className = "",
  isLoading = false,
}) {
  const containerRef = useRef(null);
  const handlersRef = useRef({ onClick, onSelected, onHover });

  useEffect(() => {
    handlersRef.current = { onClick, onSelected, onHover };
  }, [onClick, onSelected, onHover]);

  // Render / update Plotly traces & layout without tearing down WebGL context
  useEffect(() => {
    const elem = containerRef.current;
    if (!elem) return;

    const clonedData = data ? JSON.parse(JSON.stringify(data)) : [];
    const mergedLayout = {
      autosize: true,
      margin: { l: 50, r: 30, t: 50, b: 50 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: BASE_FONT,
      ...layout,
      xaxis: { ...BASE_AXIS, ...layout?.xaxis },
      yaxis: { ...BASE_AXIS, ...layout?.yaxis },
    };
    const mergedConfig = { ...BASE_CONFIG, ...config };

    Plotly.react(elem, clonedData, mergedLayout, mergedConfig).then(() => {
      elem.removeAllListeners?.("plotly_click");
      elem.removeAllListeners?.("plotly_selected");
      elem.removeAllListeners?.("plotly_hover");

      elem.on?.("plotly_click", (e) => handlersRef.current.onClick?.(e));
      elem.on?.("plotly_selected", (e) => handlersRef.current.onSelected?.(e));
      elem.on?.("plotly_hover", (e) => handlersRef.current.onHover?.(e));
    });
  }, [data, layout, config]);

  // Safe ResizeObserver + cleanup only on unmount
  useEffect(() => {
    const elem = containerRef.current;
    if (!elem) return;

    const resizeObserver = new ResizeObserver(() => {
      if (
        elem.data &&
        elem.isConnected &&
        elem.offsetParent !== null &&
        elem.clientWidth > 0 &&
        elem.clientHeight > 0
      ) {
        Promise.resolve(Plotly.Plots.resize(elem)).catch(() => { });
      }
    });
    resizeObserver.observe(elem);

    return () => {
      resizeObserver.disconnect();
      elem.removeAllListeners?.("plotly_click");
      elem.removeAllListeners?.("plotly_selected");
      elem.removeAllListeners?.("plotly_hover");
      Plotly.purge(elem);
    };
  }, []);

  return (
    <div className={`relative w-full h-full flex flex-col ${className}`}>
      {isLoading && (
        <div className="absolute inset-0 bg-white/70 backdrop-blur-xs flex items-center justify-center z-10 rounded-xl">
          <div className="flex items-center gap-2 text-xs font-semibold text-purple-700 bg-purple-50 px-3 py-1.5 rounded-lg border border-purple-200">
            <span className="w-2 h-2 rounded-full bg-purple-600 animate-ping"></span>
            Renderowanie wykresu...
          </div>
        </div>
      )}
      <div ref={containerRef} style={style} className="w-full flex-1" />
    </div>
  );
}