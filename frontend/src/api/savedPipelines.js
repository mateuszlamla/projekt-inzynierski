import { apiClient } from "./client";

/**
 * Moduł API: zapisane potoki
 */
export const savedPipelinesApi = {
  list: async () => (await apiClient.get("/api/pipelines")).data.pipelines,
  get: async (id) => (await apiClient.get(`/api/pipelines/${id}`)).data.pipeline,
  create: async (name, graph) =>
    (await apiClient.post("/api/pipelines", { name, graph })).data.pipeline,
  update: async (id, name, graph) =>
    (await apiClient.put(`/api/pipelines/${id}`, { name, graph })).data.pipeline,
  remove: async (id) => {
    await apiClient.delete(`/api/pipelines/${id}`);
  },
};
