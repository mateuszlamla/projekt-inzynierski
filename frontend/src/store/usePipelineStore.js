import { create } from "zustand";

export const usePipelineStore = create((set) => ({
  nodes: [],
  edges: [],

  setNodes: (updater) =>
    set((state) => ({
      nodes: typeof updater === "function" ? updater(state.nodes) : updater,
    })),

  setEdges: (updater) =>
    set((state) => ({
      edges: typeof updater === "function" ? updater(state.edges) : updater,
    })),

  addNode: (node) =>
    set((state) => ({
      nodes: [...state.nodes, node],
    })),

  updateNodePosition: (id, x, y) =>
    set((state) => ({
      nodes: state.nodes.map((n) => (n.id === id ? { ...n, x, y } : n)),
    })),

  // Przesunięcie widoku planszy; w store, żeby przetrwało zmianę zakładki
  pan: { x: 0, y: 0 },
  panBy: (dx, dy) =>
    set((state) => ({ pan: { x: state.pan.x + dx, y: state.pan.y + dy } })),
  setPan: (pan) => set({ pan }),

  renameNode: (nodeId, label) =>
    set((state) => ({
      nodes: state.nodes.map((n) => (n.id === nodeId ? { ...n, label } : n)),
    })),

  updateNodeData: (nodeId, newData) =>
    set((state) => ({
      nodes: state.nodes.map((n) =>
        n.id === nodeId ? { ...n, data: { ...n.data, ...newData } } : n,
      ),
    })),

  deleteNode: (nodeId) =>
    set((state) => ({
      nodes: state.nodes.filter((n) => n.id !== nodeId),
      edges: state.edges.filter(
        (e) => e.source !== nodeId && e.target !== nodeId,
      ),
    })),

  addEdge: (edge) =>
    set((state) => {
      // Raport przyjmuje wiele połączeń; pozostałe porty mają jedno, więc nowe je zastępuje
      const target = state.nodes.find((n) => n.id === edge.target);
      const kept = state.edges.filter(
        (e) =>
          e.id !== edge.id &&
          (target?.type === "report" ||
            e.target !== edge.target ||
            (e.targetPort ?? 0) !== (edge.targetPort ?? 0)),
      );
      return { edges: [...kept, edge] };
    }),

  // Kolumny, liczba wierszy i ostrzeżenia węzłów po przeliczeniu na serwerze
  syncDatasets: (datasets) =>
    set((state) => ({
      nodes: state.nodes.map((n) => {
        const dataset = datasets.find((d) => d.file_id === n.data?.fileId);
        if (!dataset) return n;
        return {
          ...n,
          data: {
            ...n.data,
            columns: dataset.columns,
            columnTypes: dataset.column_types,
            rowsCount: dataset.rows_count,
            warnings: dataset.warnings,
          },
        };
      }),
    })),

  deleteEdge: (edgeId) =>
    set((state) => ({
      edges: state.edges.filter((e) => e.id !== edgeId),
    })),

  clearPipeline: () => set({ nodes: [], edges: [] }),
}));
