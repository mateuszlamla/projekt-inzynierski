import { API_BASE_URL, apiClient } from "./client";

// Backend podaje adres logo względem siebie, a <img> potrzebuje pełnego
const withLogoUrl = ({ brand, fonts }) => ({
  brand: { ...brand, logo_url: brand.logo_url && `${API_BASE_URL}${brand.logo_url}` },
  fonts,
});

export const brandApi = {
  get: async () => {
    const res = await apiClient.get("/api/brand");
    return withLogoUrl(res.data);
  },

  // Kolory i czcionki (także report_*): null przywraca wartość domyślną
  update: async (changes) => {
    const res = await apiClient.put("/api/brand", changes);
    return withLogoUrl(res.data);
  },

  uploadLogo: async (file) => {
    const formData = new FormData();
    formData.append("file", file);
    const res = await apiClient.put("/api/brand/logo", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return withLogoUrl(res.data);
  },

  deleteLogo: async () => {
    const res = await apiClient.delete("/api/brand/logo");
    return withLogoUrl(res.data);
  },

  reset: async () => {
    const res = await apiClient.delete("/api/brand");
    return withLogoUrl(res.data);
  },
};
