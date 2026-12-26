import { useMemo } from "react";
import { TRANSFORM_TYPES } from "../components/pipeline/transformNodes.js";

/**
 * Szuka w górę potoku najbliższego węzła z wgranymi danymi (data.fileId), dzięki czemu
 * węzeł wykresu lub analizy może stać za transformacjami, a nie tylko tuż za importem.
 * Gdy takiego węzła nie ma, zwraca bezpośredniego poprzednika (albo null).
 */
export function findSourceNode(nodeId, nodes, connections) {
  const upstreamOf = (id) => {
    const connection = connections.find((c) => c.target === id);
    return connection ? nodes.find((n) => n.id === connection.source) ?? null : null;
  };

  const directInput = upstreamOf(nodeId);
  const visited = new Set([nodeId]);
  let current = directInput;

  // visited chroni przed nieskończoną pętlą, gdy połączenia tworzą cykl
  while (current && !visited.has(current.id)) {
    // Niezastosowana transformacja zatrzymuje szukanie: dane sprzed niej byłyby błędne
    if (TRANSFORM_TYPES.includes(current.type)) {
      return isReady(current, nodes, connections) ? current : withoutData(current);
    }
    if (current.data?.fileId) return current;
    visited.add(current.id);
    current = upstreamOf(current.id);
  }
  return directInput;
}

/** Węzeł z danymi dla każdego wejścia (w kolejności portów) albo null. */
export function findInputNodes(node, nodes, connections) {
  return Array.from({ length: node.inputs }, (_, port) => {
    const connection = connections.find((c) => c.target === node.id && (c.targetPort ?? 0) === port);
    const input = connection && nodes.find((n) => n.id === connection.source);
    if (!input) return null;
    const source = TRANSFORM_TYPES.includes(input.type) || input.data?.fileId
      ? input
      : findSourceNode(input.id, nodes, connections);
    if (!source || source.pending) return null;
    return TRANSFORM_TYPES.includes(source.type) && !isReady(source, nodes, connections)
      ? null
      : source;
  });
}

// Wynik transformacji bez danych: węzły za nią nie mogą użyć starego file_id
function withoutData(node) {
  const data = { ...node.data, fileId: undefined, columns: [], columnTypes: undefined };
  return { ...node, data, pending: true };
}

function isReady(node, nodes, connections) {
  return Boolean(node.data?.fileId) && !isOutdated(node, nodes, connections);
}

/**
 * Czy wynik transformacji powstał z innych danych niż te, które ma teraz na wejściu
 * (nowy plik, inne połączenie, usunięty węzeł, nieaktualny poprzednik).
 */
export function isOutdated(node, nodes, connections, visited = new Set()) {
  if (!TRANSFORM_TYPES.includes(node.type) || !node.data?.fileId) return false;
  if (visited.has(node.id)) return true;
  const seen = new Set(visited).add(node.id);

  return Array.from({ length: node.inputs }).some((_, port) => {
    let current = node;
    let inputPort = port;
    // Idziemy w górę do pierwszego węzła, który ma albo tworzy dane
    for (const passed = new Set(); ; inputPort = 0) {
      const link = connections.find(
        (c) => c.target === current.id && (current !== node || (c.targetPort ?? 0) === inputPort),
      );
      current = link && nodes.find((n) => n.id === link.source);
      if (!current || passed.has(current.id)) return true;
      passed.add(current.id);
      if (TRANSFORM_TYPES.includes(current.type) || current.data?.fileId) break;
    }
    return (
      current.data?.fileId !== node.data.inputs?.[port] ||
      isOutdated(current, nodes, connections, seen)
    );
  });
}

// Wyniki obliczone z konkretnego zbioru; po jego zmianie nie mogą zostać w węźle
const RESULT_KEYS = [
  "request",
  "result",
  "statsResult",
  "modelResult",
  "chartImage",
  "pythonCode",
  "summary",
];

/** Czyści wyniki policzone ze zbioru, który nie jest już wejściem węzła. */
export function dropOutdatedResults(nodes, connections) {
  let changed = false;
  const next = nodes.map((node) => {
    const usedId = node.data?.request?.file_id;
    if (!usedId || findSourceNode(node.id, nodes, connections)?.data?.fileId === usedId) {
      return node;
    }
    changed = true;
    const data = { ...node.data };
    RESULT_KEYS.forEach((key) => delete data[key]);
    return { ...node, data };
  });
  return changed ? next : nodes;
}

// Typy liczbowe Polars, np. Int64, UInt8, Float64, Decimal(precision=10, scale=2)
const NUMERIC_TYPE = /^(U?Int\d+|Float\d+|Decimal)/;

// Bez informacji o typach zwraca wszystkie kolumny, a poprawność sprawdza backend
export function numericColumnsOf(columns, columnTypes) {
  return columnTypes ? columns.filter((c) => NUMERIC_TYPE.test(columnTypes[c])) : columns;
}

export function useUpstreamDataset(node, nodes, connections) {
  return useMemo(() => {
    const sourceNode = findSourceNode(node.id, nodes, connections);
    const columns = sourceNode?.data?.columns || [];
    return {
      sourceNode,
      fileId: sourceNode?.data?.fileId,
      pending: Boolean(sourceNode?.pending),
      columns,
      numericColumns: numericColumnsOf(columns, sourceNode?.data?.columnTypes),
    };
  }, [node.id, nodes, connections]);
}
