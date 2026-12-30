import test from "node:test";
import assert from "node:assert/strict";
import { applyReplaced, refreshNodes, withoutImages } from "../src/utils/pipelineGraph.js";

const dataset = (id, rows = 3) => ({
  file_id: id,
  columns: ["a"],
  column_types: { a: "Int64" },
  rows_count: rows,
  warnings: [],
});

const fresh = { columns: ["a"], columnTypes: { a: "Int64" }, rowsCount: 3, warnings: [] };

test("zwraca tę samą tablicę, gdy nic się nie zmieniło", () => {
  const nodes = [{ id: "1", type: "csv", data: { fileId: "f", ...fresh } }, { id: "2" }];
  assert.equal(refreshNodes(nodes, [dataset("f")]), nodes);
});

test("odświeża opis zbioru i czyści węzeł z brakującym plikiem", () => {
  const nodes = [
    { id: "1", type: "csv", data: { fileId: "f", ...fresh } },
    { id: "2", type: "filter", data: { fileId: "brak", inputs: ["f"], params: { x: 1 } } },
  ];
  const [csv, filter] = refreshNodes(nodes, [dataset("f", 7)]);
  assert.equal(csv.data.rowsCount, 7);
  assert.equal(filter.data.fileId, undefined);
  assert.equal(filter.data.inputs, undefined);
  assert.deepEqual(filter.data.params, { x: 1 });
  assert.match(filter.data.error, /Zastosuj/);
});

test("przestawia na kopie tylko węzły, których zbiory skopiowano", () => {
  const nodes = [
    { id: "1", data: { fileId: "src" } },
    { id: "2", data: { fileId: "p", inputs: ["src"] } },
    { id: "3", data: { fileId: "c", inputs: ["p"] } },
    { id: "4", data: { fileId: "other", inputs: ["p"] } },
  ];
  const next = applyReplaced(nodes, { p: "p2", c: "c2" });
  assert.deepEqual(next.map((n) => n.data.fileId), ["src", "p2", "c2", "other"]);
  assert.deepEqual(next[2].data.inputs, ["p2"]);
  // Nieskopiowany węzeł zostaje przy starym wejściu, więc pokaże się jako nieaktualny
  assert.deepEqual(next[3].data.inputs, ["p"]);
});

test("usuwa obrazy wykresów, resztę zostawia", () => {
  const nodes = [{ id: "1", data: { chartImage: "abc", request: { file_id: "f" } } }];
  assert.deepEqual(withoutImages(nodes)[0].data, { request: { file_id: "f" } });
  assert.equal(nodes[0].data.chartImage, "abc");
});
