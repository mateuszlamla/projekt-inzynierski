import { create } from "zustand";
import { keepDraft, readDraft } from "../utils/pipelineDraft";

export const MIN_ZOOM = 0.25;
export const MAX_ZOOM = 2;

const EMPTY = {
  nodes: [],
  edges: [],
  pan: { x: 0, y: 0 },
  zoom: 1,
  // Zapisany potok otwarty na planszy (null: jeszcze niezapisany)
  savedId: null,
  savedName: null,
  // Czy węzły lub połączenia zmieniły się od ostatniego zapisu
  dirty: false,
};

export const usePipelineStore = create((set) => ({
  ...EMPTY,
  // Rośnie przy podmianie całej planszy, która nie jest zmianą użytkownika
  generation: 0,
  ...readDraft(),

  loadPipeline: ({ id, name, graph }) =>
    set(({ generation }) => ({
      ...EMPTY,
      nodes: graph.nodes,
      edges: graph.edges,
      pan: graph.view?.pan ?? EMPTY.pan,
      zoom: graph.view?.zoom ?? EMPTY.zoom,
      savedId: id,
      savedName: name,
      generation: generation + 1,
    })),

  // sent: stan wysłany na serwer; zmiany zrobione w czasie zapisu zostają niezapisane
  markSaved: ({ id, name }, sent) =>
    set((state) => ({
      savedId: id,
      savedName: name,
      dirty: state.nodes !== sent.nodes || state.edges !== sent.edges,
    })),

  forgetSaved: (id) =>
    set((state) => (state.savedId === id ? { savedId: null, savedName: null, dirty: true } : {})),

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
  panBy: (dx, dy) =>
    set((state) => ({ pan: { x: state.pan.x + dx, y: state.pan.y + dy } })),
  setPan: (pan) => set({ pan }),

  // Skaluje planszę tak, by punkt center (piksele od rogu widoku) został w miejscu
  zoomBy: (step, center) =>
    set(({ zoom, pan }) => {
      const next = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom + step));
      const ratio = next / zoom;
      return {
        zoom: next,
        pan: {
          x: center.x - (center.x - pan.x) * ratio,
          y: center.y - (center.y - pan.y) * ratio,
        },
      };
    }),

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

  clearPipeline: () => set(({ generation }) => ({ ...EMPTY, generation: generation + 1 })),
}));

usePipelineStore.subscribe((state, previous) => {
  const edited = state.nodes !== previous.nodes || state.edges !== previous.edges;
  if (edited && !state.dirty && state.generation === previous.generation) {
    usePipelineStore.setState({ dirty: true });
  }
});

keepDraft(usePipelineStore);
