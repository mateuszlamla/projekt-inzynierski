import { create } from "zustand";
import { chartApi } from "../api/charts";

const initialConfig = {
  chartType: "bar", // bar, line, scatter, pie, heatmap
  xAxis: "",
  yAxis: "",
  color: "",
  size: "",
  aggregation: "sum", // sum, mean, count, min, max, median
  sortOrder: "none", // none, desc, asc, alpha
  limit: "all",
  orientation: "vertical", // vertical, horizontal
  palette: "custom",
  theme: "white",
  colorHex: "#a855f7",
  title: "",
  xLabel: "",
  yLabel: "",
  rotation: 45,
  showGrid: true,
  showValues: false,
  filters: [], // [{ column, operator, value }]
  downsample: null, // null (auto), true, false
  downsampleThreshold: 1000,
  layoutOverrides: {},
};

/**
 * Globalny magazyn stanu konfiguracji i podglądu wykresów (Sekcja 2)
 */
let latestChartFetchSeq = 0;
let latestStaticRenderSeq = 0;

export const useChartStore = create((set, get) => ({
  ...initialConfig,

  // Wyniki z serwera
  chartImage: null,
  pythonCode: null,
  summary: null,
  rawData: null, // Surowe dane JSON z Task 1.2 ({ status, x, y, meta, summary })
  isLoading: false,
  error: null,
  recommendations: [],
  isSuggesting: false,
  suggestionError: null,

  // Akcje modyfikacji konfiguracji
  setChartType: (chartType) => set({ chartType }),

  setAxis: (axisKey, colName) => set({ [axisKey]: colName }),

  setFilters: (filters) => set({ filters }),

  addFilter: (filter) =>
    set((state) => ({ filters: [...state.filters, filter] })),

  removeFilter: (index) =>
    set((state) => ({ filters: state.filters.filter((_, i) => i !== index) })),

  updateConfig: (partial) => set((state) => ({ ...state, ...partial })),

  resetConfig: () =>
    set({
      ...initialConfig,
      chartImage: null,
      pythonCode: null,
      summary: null,
      rawData: null,
      error: null,
      recommendations: [],
      isSuggesting: false,
      suggestionError: null,
    }),

  // Asynchroniczne pobieranie surowych danych wykresu (Task 1.2 - JSON zamiast PNG)
  fetchChartData: async (
    fileId,
    xColOverride,
    yColOverride,
    groupColOverride,
    sizeColOverride
  ) => {
    const state = get();
    const xCol = xColOverride || state.xAxis;
    const yCol = yColOverride || state.yAxis;
    const groupCol =
      groupColOverride !== undefined ? groupColOverride : state.color;
    const sizeCol =
      sizeColOverride !== undefined ? sizeColOverride : state.size;

    if (!fileId || !xCol || !yCol) {
      set({ error: "Wybierz plik oraz kolumny osi X i Y" });
      return;
    }

    const reqSeq = ++latestChartFetchSeq;
    set({ isLoading: true, error: null });

    try {
      const payload = {
        file_id: fileId,
        x_col: xCol,
        y_col: yCol,
        group_col: groupCol || null,
        size_col: sizeCol || null,
        aggregation:
          state.chartType === "scatter" || state.chartType === "box"
            ? "raw"
            : state.aggregation,
        sort_order: state.sortOrder,
        limit: state.limit === "all" ? null : parseInt(state.limit, 10),
        chart_type: state.chartType,
        filters:
          state.filters && state.filters.length > 0 ? state.filters : null,
        downsample: state.downsample,
        downsample_threshold: state.downsampleThreshold,
      };

      const res = await chartApi.getChartData(payload);
      if (reqSeq !== latestChartFetchSeq) return;

      if (res.status === "error" || res.error) {
        set({
          error: res.error || "Błąd pobierania danych wykresu",
          isLoading: false,
        });
        return;
      }

      set({
        rawData: res,
        summary: res.summary || res.meta?.summary,
        isLoading: false,
      });
      return res;
    } catch (err) {
      if (reqSeq !== latestChartFetchSeq) return;
      set({
        error: err.message || "Błąd pobierania danych wykresu",
        isLoading: false,
      });
    }
  },

  fetchSuggestions: async (fileId, columns) => {
    if (!fileId || !columns || columns.length === 0) {
      set({
        suggestionError:
          "Wybierz plik oraz co najmniej jedną kolumnę do analizy.",
      });
      return;
    }

    set({ isSuggesting: true, suggestionError: null });

    try {
      const res = await chartApi.getChartSuggestion(fileId, columns);
      set({
        recommendations: res.recommendations || [],
        isSuggesting: false,
      });
      return res;
    } catch (err) {
      set({
        suggestionError: err.message || "Błąd pobierania rekomendacji.",
        isSuggesting: false,
      });
    }
  },

  applyRecommendation: (rec) => {
    if (!rec) return;
    set((state) => {
      const nextType =
        rec.chart_type === "area"
          ? "line"
          : rec.chart_type === "histogram"
            ? "bar"
            : rec.chart_type;

      if (nextType === "box" && !rec.suggested_y && rec.suggested_x) {
        return {
          chartType: "box",
          yAxis: rec.suggested_x,
        };
      }

      return {
        chartType: nextType,
        xAxis: rec.suggested_x || state.xAxis,
        yAxis: rec.suggested_y || state.yAxis,
        aggregation:
          rec.default_aggregation && rec.default_aggregation !== "none"
            ? rec.default_aggregation
            : state.aggregation,
      };
    });
  },

  // Asynchroniczne generowanie statycznego wykresu PNG (Matplotlib) dla wszystkich typów wykresów
  generateChart: async (
    fileId,
    xColOverride,
    yColOverride,
    groupColOverride,
    sizeColOverride
  ) => {
    const state = get();
    const xCol = xColOverride || state.xAxis;
    const yCol = yColOverride || state.yAxis;
    const groupCol =
      groupColOverride !== undefined ? groupColOverride : state.color;
    const sizeCol =
      sizeColOverride !== undefined ? sizeColOverride : state.size;

    if (!fileId || !xCol || !yCol) {
      set({ error: "Wybierz plik oraz kolumny osi X i Y" });
      return;
    }

    const reqSeq = ++latestStaticRenderSeq;
    set({ isLoading: true, error: null });

    try {
      const payload = {
        file_id: fileId,
        chart_type: state.chartType,
        x_col: xCol,
        y_col: yCol,
        group_col: groupCol || null,
        size_col: sizeCol || null,
        aggregation:
          state.chartType === "scatter" || state.chartType === "box"
            ? "raw"
            : state.aggregation,
        sort_order: state.sortOrder,
        limit: state.limit === "all" ? null : parseInt(state.limit, 10),
        orientation: state.orientation,
        color: state.colorHex,
        palette: state.palette,
        theme: state.theme,
        title: state.title || null,
        x_label: state.xLabel || null,
        y_label: state.yLabel || null,
        rotation: parseInt(state.rotation, 10) || 0,
        show_grid: state.showGrid !== false,
        show_values: Boolean(state.showValues),
        filters:
          state.filters && state.filters.length > 0 ? state.filters : null,
        downsample: state.downsample,
        downsample_threshold: state.downsampleThreshold,
      };

      const res = await chartApi.renderStaticChart(payload);
      if (reqSeq !== latestStaticRenderSeq) return;

      if (res.error) {
        set({ error: res.error, isLoading: false });
        return;
      }

      set({
        chartImage: res.image,
        pythonCode: res.code || state.pythonCode,
        summary: res.summary || state.summary,
        isLoading: false,
      });
      return res;
    } catch (err) {
      if (reqSeq !== latestStaticRenderSeq) return;
      const detail = err.response?.data?.detail;
      set({
        error:
          (typeof detail === "string" ? detail : null) ||
          err.message ||
          "Błąd generowania wykresu",
        isLoading: false,
      });
    }
  },
}));
