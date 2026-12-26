import { apiClient } from "./client";

/**
 * Moduł API: Analizy statystyczne i regresja (Sekcja 3)
 */
export const analysisApi = {
  // columns: lista kolumn albo null dla wszystkich
  getDescriptiveStats: async (payload) => {
    const res = await apiClient.post("/analysis/descriptive", payload);
    return res.data;
  },

  // columns: lista kolumn albo null dla wszystkich liczbowych; method: "pearson" | "spearman"
  getCorrelation: async (payload) => {
    const res = await apiClient.post("/analysis/correlation", payload);
    return res.data;
  },

  // Wartości kolumny grupującej z licznościami, od najczęstszej
  getGroupValues: async (payload) => {
    const res = await apiClient.post("/analysis/group-values", payload);
    return res.data;
  },

  runTTest: async (payload) => {
    const res = await apiClient.post("/analysis/t-test", payload);
    return res.data;
  },

  runChiSquare: async (payload) => {
    const res = await apiClient.post("/analysis/chi-square", payload);
    return res.data;
  },

  // method: "iqr" | "zscore"; threshold: wielokrotność IQR albo liczba odchyleń standardowych
  getOutliers: async (payload) => {
    const res = await apiClient.post("/analysis/outliers", payload);
    return res.data;
  },

  // k: null oznacza automatyczny dobór liczby klastrów
  getKMeans: async (payload) => {
    const res = await apiClient.post("/analysis/kmeans", payload);
    return res.data;
  },

  trainLinearRegression: async (payload) => {
    const res = await apiClient.post("/ml/linear_regression", payload);
    return res.data;
  },
};
