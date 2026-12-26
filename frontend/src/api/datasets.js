import { apiClient } from "./client";

/**
 * Moduł API: Zbiory danych i operacje ETL (Sekcja 1)
 */
export const datasetApi = {
  uploadCsv: async (file, { separator = "auto", encoding = "auto" } = {}) => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("separator", separator);
    formData.append("encoding", encoding);

    const res = await apiClient.post("/upload-csv", formData, {
      headers: {
        "Content-Type": "multipart/form-data",
      },
      // Bez limitu czasu: duży plik może się wgrywać dłużej niż domyślne 30 s
      timeout: 0,
    });
    return res.data;
  },

  getViewData: async (fileId, limit = 50, offset = 0) => {
    const res = await apiClient.get("/data/view", {
      params: { file_id: fileId, limit, offset },
    });
    return res.data;
  },

  getProfile: async (fileId) => {
    const res = await apiClient.get("/data/profile", {
      params: { file_id: fileId },
      timeout: 0,
    });
    return res.data;
  },

  listDatasets: async () => {
    const res = await apiClient.get("/datasets");
    return res.data;
  },
};
