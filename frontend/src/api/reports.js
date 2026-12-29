import { apiClient } from "./client";

// Nazwa pliku z nagłówka Content-Disposition: najpierw pełna nazwa UTF-8, potem wersja ASCII
export function filenameFromDisposition(disposition, fallback = "raport.pdf") {
  if (!disposition) return fallback;
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (encoded) return decodeURIComponent(encoded[1]);
  const plain = /filename="([^"]+)"/i.exec(disposition);
  return plain ? plain[1] : fallback;
}

// Pierwsza odpowiedź lokalnego modelu (Ollama ładuje go do pamięci) trwa dłużej niż
// domyślne 30 s klienta; backend sam przerywa wywołanie po LLM_TIMEOUT_S
const AI_DESCRIPTION_TIMEOUT_MS = 120_000;

/**
 * Moduł API: Raporty PDF (Sekcja 3)
 * report: { title, file_id, sections: [{ type, heading?, request | content, ai_description? }] }
 */
export const reportsApi = {
  // Ten sam raport co PDF, jako HTML do podglądu w iframe
  getPreview: async (report) => {
    const res = await apiClient.post("/api/reports/preview", report, {
      responseType: "text",
      // Raport przelicza wszystkie analizy od nowa, więc na dużych zbiorach trwa to długo
      timeout: 0,
    });
    return res.data;
  },

  getPdf: async (report) => {
    const res = await apiClient.post("/api/reports/pdf", report, {
      responseType: "blob",
      timeout: 0,
    });
    return {
      blob: res.data,
      filename: filenameFromDisposition(res.headers["content-disposition"]),
    };
  },

  // Opis wyników jednej sekcji: { text, model }; użytkownik może go poprawić przed raportem
  generateAiDescription: async (body) => {
    const res = await apiClient.post("/api/reports/ai-description", body, {
      timeout: AI_DESCRIPTION_TIMEOUT_MS,
    });
    return res.data;
  },
};
