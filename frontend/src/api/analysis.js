import { apiClient } from "./client";

// Na dużych zbiorach analizy liczą się dłużej niż domyślne 30 s klienta
const NO_TIMEOUT = { timeout: 0 };

/**
 * Moduł API: Analizy statystyczne i regresja (Sekcja 3)
 */
export const analysisApi = {
  // columns: lista kolumn albo null dla wszystkich
  getDescriptiveStats: async (payload) => {
    const res = await apiClient.post("/analysis/descriptive", payload, NO_TIMEOUT);
    return res.data;
  },

  // columns: lista kolumn albo null dla wszystkich liczbowych; method: "pearson" | "spearman"
  getCorrelation: async (payload) => {
    const res = await apiClient.post("/analysis/correlation", payload, NO_TIMEOUT);
    return res.data;
  },

  // Wartości kolumny grupującej z licznościami, od najczęstszej
  getGroupValues: async (payload) => {
    const res = await apiClient.post("/analysis/group-values", payload, NO_TIMEOUT);
    return res.data;
  },

  runTTest: async (payload) => {
    const res = await apiClient.post("/analysis/t-test", payload, NO_TIMEOUT);
    return res.data;
  },

  runChiSquare: async (payload) => {
    const res = await apiClient.post("/analysis/chi-square", payload, NO_TIMEOUT);
    return res.data;
  },

  // method: "iqr" | "zscore"; threshold: wielokrotność IQR albo liczba odchyleń standardowych
  getOutliers: async (payload) => {
    const res = await apiClient.post("/analysis/outliers", payload, NO_TIMEOUT);
    return res.data;
  },

  // k: null oznacza automatyczny dobór liczby klastrów
  getKMeans: async (payload) => {
    const res = await apiClient.post("/analysis/kmeans", payload, NO_TIMEOUT);
    return res.data;
  },

  getPCA: async (payload) => {
    const res = await apiClient.post("/analysis/pca", payload, NO_TIMEOUT);
    return res.data;
  },

  trainLinearRegression: async (payload) => {
    const res = await apiClient.post("/ml/linear_regression", payload, NO_TIMEOUT);
    return res.data;
  },
};
