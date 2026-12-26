import { useMemo } from "react";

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
    if (current.data?.fileId) return current;
    visited.add(current.id);
    current = upstreamOf(current.id);
  }
  return directInput;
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
