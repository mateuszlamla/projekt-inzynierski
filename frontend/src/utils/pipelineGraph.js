/**
 * Plansza potoku jako dokument do zapisania i porządkowanie węzłów po wczytaniu.
 */

export const GRAPH_VERSION = 1;

export function toGraph({ nodes, edges, pan, zoom }) {
  return { version: GRAPH_VERSION, nodes, edges, view: { pan, zoom } };
}

const MISSING_UPLOAD = "Brak pliku na serwerze: wgraj go ponownie";
const MISSING_RESULT = "Brak wyniku na serwerze: kliknij „Zastosuj”";

// Pola opisujące zbiór; bez niego na serwerze tracą sens
const DATASET_KEYS = ["fileId", "columns", "columnTypes", "rowsCount", "inputs", "status", "warnings"];

/**
 * Uzgadnia węzły z listą zbiorów na serwerze: odświeża opis danych, a węzłom, których
 * zbioru już nie ma, usuwa go i ustawia komunikat. Bez zmian zwraca tę samą tablicę.
 */
export function refreshNodes(nodes, datasets) {
  const byId = new Map(datasets.map((d) => [d.file_id, d]));
  let changed = false;
  const next = nodes.map((node) => {
    if (!node.data?.fileId) return node;
    const dataset = byId.get(node.data.fileId);
    const data = { ...node.data };
    if (!dataset) {
      DATASET_KEYS.forEach((key) => delete data[key]);
      data.error = node.type === "csv" ? MISSING_UPLOAD : MISSING_RESULT;
    } else {
      const fresh = {
        columns: dataset.columns,
        columnTypes: dataset.column_types,
        rowsCount: dataset.rows_count,
        warnings: dataset.warnings,
      };
      if (Object.entries(fresh).every(([k, v]) => JSON.stringify(data[k]) === JSON.stringify(v))) {
        return node;
      }
      Object.assign(data, fresh);
    }
    changed = true;
    return { ...node, data };
  });
  return changed ? next : nodes;
}

/**
 * Serwer nie nadpisuje zbiorów zapisanych potoków, tylko tworzy kopie. Przestawia węzły
 * planszy na te kopie: replaced to {stary file_id: nowy}.
 */
export function applyReplaced(nodes, replaced) {
  return nodes.map((node) => {
    const fileId = replaced[node.data?.fileId];
    if (!fileId) return node;
    const inputs = node.data.inputs?.map((id) => replaced[id] ?? id);
    return { ...node, data: { ...node.data, fileId, inputs } };
  });
}

/** Plansza bez obrazów wykresów, które zajmują najwięcej miejsca. */
export function withoutImages(nodes) {
  return nodes.map((node) => {
    if (!node.data?.chartImage) return node;
    const data = { ...node.data };
    delete data.chartImage;
    return { ...node, data };
  });
}
