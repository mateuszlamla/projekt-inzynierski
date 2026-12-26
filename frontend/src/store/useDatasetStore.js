import { create } from "zustand";
import { datasetApi } from "../api/datasets";

export const useDatasetStore = create((set, get) => ({
  fileId: null,
  fileName: null,
  columns: [],
  columnTypes: {},
  rowsCount: 0,
  previewData: [],
  availableDatasets: [],
  isLoading: false,
  error: null,

  setDataset: ({ fileId, columns, columnTypes, rowsCount, fileName }) => {
    set({
      fileId,
      fileName: fileName || fileId,
      columns: columns || [],
      columnTypes: columnTypes || {},
      rowsCount: rowsCount || 0,
      error: null,
    });
    if (fileId) {
      get().fetchPreview(50);
    }
  },

  setPreviewData: (previewData) => set({ previewData }),
  setLoading: (isLoading) => set({ isLoading }),
  setError: (error) => set({ error }),

  clearDataset: () =>
    set({
      fileId: null,
      fileName: null,
      columns: [],
      columnTypes: {},
      rowsCount: 0,
      previewData: [],
      error: null,
    }),

  fetchDatasets: async () => {
    try {
      const res = await datasetApi.listDatasets();
      const list = res.datasets || [];
      set({ availableDatasets: list });

      // Auto-select first backend dataset if store is currently empty
      if (!get().fileId && list.length > 0) {
        const first = list[0];
        get().setDataset({
          fileId: first.file_id,
          fileName: first.file_name,
          columns: first.columns,
          columnTypes: first.column_types,
          rowsCount: first.rows_count,
        });
      }
      return list;
    } catch {
      return [];
    }
  },

  selectDataset: async (targetFileId) => {
    if (!targetFileId) {
      get().clearDataset();
      return;
    }
    const found = get().availableDatasets.find(
      (d) => d.file_id === targetFileId
    );
    if (found) {
      get().setDataset({
        fileId: found.file_id,
        fileName: found.file_name,
        columns: found.columns,
        columnTypes: found.column_types,
        rowsCount: found.rows_count,
      });
    } else {
      set({ fileId: targetFileId, fileName: targetFileId });
      await get().fetchPreview(50);
    }
  },

  uploadFile: async (file) => {
    if (!file) return;
    set({ isLoading: true, error: null });
    try {
      const data = await datasetApi.uploadCsv(file);
      set({
        fileId: data.file_id,
        fileName: data.file_name || file.name,
        columns: data.columns || [],
        columnTypes: data.column_types || {},
        rowsCount: data.rows_count || 0,
        isLoading: false,
      });

      get().fetchDatasets();

      try {
        const previewRes = await datasetApi.getViewData(data.file_id, 50);
        if (previewRes && !previewRes.error) {
          set({
            previewData: previewRes.data || [],
            columnTypes: previewRes.column_types || data.column_types || {},
          });
        }
      } catch (e) {
        console.warn("Nie udało się automatycznie pobrać podglądu tabeli", e);
      }

      return data;
    } catch (err) {
      set({
        error: err.message || "Błąd podczas wgrywania pliku CSV",
        isLoading: false,
      });
      throw err;
    }
  },

  fetchPreview: async (limit = 50) => {
    const { fileId } = get();
    if (!fileId) return;
    set({ isLoading: true });
    try {
      const data = await datasetApi.getViewData(fileId, limit);
      if (!data.error) {
        set({
          previewData: data.data || [],
          columns: data.columns || [],
          columnTypes: data.column_types || {},
          rowsCount: data.total_rows ?? get().rowsCount,
        });
      }
    } catch (err) {
      set({ error: err.message || "Błąd pobierania podglądu danych" });
    } finally {
      set({ isLoading: false });
    }
  },
}));

/** Nazwa pliku do wyświetlenia; file_id to losowy identyfikator. */
export function useDatasetName(fileId) {
  return useDatasetStore(
    (s) => s.availableDatasets.find((d) => d.file_id === fileId)?.file_name ?? fileId
  );
}
