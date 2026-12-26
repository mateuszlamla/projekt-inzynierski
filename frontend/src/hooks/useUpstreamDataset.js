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
    if (current.data?.fileId || TRANSFORM_TYPES.includes(current.type)) return current;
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
    if (input.data?.fileId) return input;
    return TRANSFORM_TYPES.includes(input.type) ? null : findSourceNode(input.id, nodes, connections);
  });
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
      columns,
      numericColumns: numericColumnsOf(columns, sourceNode?.data?.columnTypes),
    };
  }, [node.id, nodes, connections]);
}
