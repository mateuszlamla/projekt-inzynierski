import assert from "node:assert/strict";
import { test } from "node:test";

import {
  dropOutdatedResults,
  findInputNodes,
  findSourceNode,
  isOutdated,
  numericColumnsOf,
} from "../src/hooks/useUpstreamDataset.js";

const csv = { id: "csv", data: { fileId: "dane.csv", columns: ["a"] } };
const filter = { id: "filter" };
const chart = { id: "chart" };
const nodes = [csv, filter, chart];

test("zwraca bezpośrednio podłączony import danych", () => {
  const connections = [{ source: "csv", target: "chart" }];
  assert.equal(findSourceNode("chart", nodes, connections), csv);
});

test("przechodzi przez transformacje do węzła z danymi", () => {
  const connections = [
    { source: "csv", target: "filter" },
    { source: "filter", target: "chart" },
  ];
  assert.equal(findSourceNode("chart", nodes, connections), csv);
});

test("bez danych w górze potoku zwraca bezpośredniego poprzednika", () => {
  const connections = [{ source: "filter", target: "chart" }];
  assert.equal(findSourceNode("chart", nodes, connections), filter);
});

test("bez połączenia wejściowego zwraca null", () => {
  assert.equal(findSourceNode("chart", nodes, []), null);
});

test("nie zapętla się na cyklu", () => {
  const connections = [
    { source: "chart", target: "filter" },
    { source: "filter", target: "chart" },
  ];
  assert.equal(findSourceNode("chart", nodes, connections), filter);
});

test("wybiera kolumny liczbowe po typie z backendu", () => {
  const types = { a: "Int64", b: "String", c: "Float64", d: "Boolean", e: "Decimal(precision=10, scale=2)" };
  assert.deepEqual(numericColumnsOf(Object.keys(types), types), ["a", "c", "e"]);
  assert.deepEqual(numericColumnsOf(["a", "b"], undefined), ["a", "b"]);
});

test("niezastosowana transformacja nie przepuszcza danych sprzed niej", () => {
  const pending = { id: "f", type: "filter" };
  const connections = [
    { source: "csv", target: "f" },
    { source: "f", target: "chart" },
  ];
  const found = findSourceNode("chart", [csv, pending, chart], connections);
  assert.equal(found.id, "f");
  assert.equal(found.pending, true);
  assert.equal(found.data.fileId, undefined);
});

test("wejścia łączenia są w kolejności portów", () => {
  const other = { id: "csv2", data: { fileId: "b" } };
  const join = { id: "j", type: "combine", inputs: 2 };
  const connections = [
    { source: "csv2", target: "j", targetPort: 1 },
    { source: "csv", target: "j", targetPort: 0 },
  ];
  assert.deepEqual(findInputNodes(join, [csv, other, join], connections), [csv, other]);
  assert.deepEqual(findInputNodes(join, [csv, other, join], []), [null, null]);
});

test("zmiana pliku albo usunięcie źródła unieważnia cały łańcuch", () => {
  const source = { id: "s", type: "csv", data: { fileId: "old" } };
  const first = { id: "f", type: "filter", inputs: 1, data: { fileId: "d1", inputs: ["old"] } };
  const second = { id: "g", type: "cast", inputs: 1, data: { fileId: "d2", inputs: ["d1"] } };
  const view = { id: "v", type: "table_view", data: {} };
  const connections = [
    { source: "s", target: "f" },
    { source: "f", target: "g" },
    { source: "g", target: "v" },
  ];
  const fresh = [source, first, second, view];
  assert.equal(findSourceNode("v", fresh, connections).data.fileId, "d2");

  const replaced = [{ ...source, data: { fileId: "new" } }, first, second, view];
  for (const nodes of [replaced, [first, second, view]]) {
    assert.equal(isOutdated(first, nodes, connections), true);
    assert.equal(isOutdated(second, nodes, connections), true);
    assert.equal(findSourceNode("v", nodes, connections).data.fileId, undefined);
  }
});

test("wyniki policzone ze starego pliku znikają z węzła", () => {
  const source = { id: "s", type: "csv", data: { fileId: "new" } };
  const bar = {
    id: "b",
    type: "bar_chart",
    data: { xCol: "a", chartImage: "x", request: { file_id: "old" } },
  };
  const connections = [{ source: "s", target: "b" }];

  const [, cleared] = dropOutdatedResults([source, bar], connections);
  assert.deepEqual(cleared.data, { xCol: "a" });

  const current = [source, { ...bar, data: { request: { file_id: "new" } } }];
  assert.equal(dropOutdatedResults(current, connections), current);
});
