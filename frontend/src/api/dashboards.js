import { apiClient } from "./client";

export const dashboardApi = {
  listDashboards: async () => {
    const res = await apiClient.get("/api/dashboards");
    return res.data;
  },

  getDashboard: async (dashboardId) => {
    const res = await apiClient.get(`/api/dashboards/${dashboardId}`);
    return res.data;
  },

  saveDashboard: async (dashboardData) => {
    const res = await apiClient.post("/api/dashboards", dashboardData);
    return res.data;
  },

  updateDashboard: async (dashboardId, patchData) => {
    const res = await apiClient.put(`/api/dashboards/${dashboardId}`, patchData);
    return res.data;
  },

  deleteDashboard: async (dashboardId) => {
    const res = await apiClient.delete(`/api/dashboards/${dashboardId}`);
    return res.data;
  },
};