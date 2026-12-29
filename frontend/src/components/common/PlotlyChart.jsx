import { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";
import { useThemeStore } from "../../store/useThemeStore";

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

const FONT_FAMILY =
  "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif";

const BASE_COLORS = {
  light: { text: "#475569", grid: "#e2e8f0", line: "#cbd5e1", tick: "#64748b" },
  dark: { text: "#cbd5e1", grid: "#334155", line: "#475569", tick: "#94a3b8" },
};

const HIGH_CONTRAST_COLORS = {
  light: { text: "#000000", grid: "#94a3b8", line: "#000000", tick: "#000000" },
  dark: { text: "#ffffff", grid: "#64748b", line: "#ffffff", tick: "#ffffff" },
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
  const appTheme = useThemeStore((s) => s.theme);
  const highContrast = useThemeStore((s) => s.highContrast);
  const handlersRef = useRef({ onClick, onSelected, onHover });

  useEffect(() => {
    handlersRef.current = { onClick, onSelected, onHover };
  }, [onClick, onSelected, onHover]);

  // Render / update Plotly traces & layout without tearing down WebGL context
  useEffect(() => {
    const elem = containerRef.current;
    if (!elem) return;

    const clonedData = data ? JSON.parse(JSON.stringify(data)) : [];
    // Wykres z własnym tłem nie zależy od motywu aplikacji, przezroczysty musi być na nim czytelny
    const palette = highContrast ? HIGH_CONTRAST_COLORS : BASE_COLORS;
    const colors = palette[layout?.paper_bgcolor ? "light" : appTheme];
    const baseAxis = {
      gridcolor: colors.grid,
      linecolor: colors.line,
      zerolinecolor: colors.line,
      tickfont: { size: 11, color: colors.tick },
    };
    const mergedLayout = {
      autosize: true,
      margin: { l: 50, r: 30, t: 50, b: 50 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { family: FONT_FAMILY, size: 12, color: colors.text },
      ...layout,
      xaxis: { ...baseAxis, ...layout?.xaxis },
      yaxis: { ...baseAxis, ...layout?.yaxis },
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
  }, [data, layout, config, appTheme, highContrast]);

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
          <div className="flex items-center gap-2 text-xs font-semibold text-brand-700 bg-brand-50 px-3 py-1.5 rounded-lg border border-brand-200">
            <span className="w-2 h-2 rounded-full bg-brand animate-ping"></span>
            Renderowanie wykresu...
          </div>
        </div>
      )}
      <div ref={containerRef} style={style} className="w-full flex-1" />
    </div>
  );
}