import { apiClient } from "./client";

/**
 * Moduł API: transformacje potoku (każdy węzeł tworzy zbiór pochodny)
 */
export const pipelineApi = {
  // targetId: przelicz istniejący zbiór węzła zamiast tworzyć nowy
  transform: async (type, params, sourceIds, targetId = null) => {
    const res = await apiClient.post(
      "/data/pipeline/transform",
      { operation: { type, params }, source_ids: sourceIds, target_id: targetId },
      // Duże zbiory przetwarzają się dłużej niż domyślne 30 s
      { timeout: 0 }
    );
    return res.data;
  },

  getCode: async (fileId) => {
    const res = await apiClient.get("/data/pipeline/code", { params: { file_id: fileId } });
    return res.data;
  },
};
