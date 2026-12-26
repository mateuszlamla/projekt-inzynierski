import assert from "node:assert/strict";
import { test } from "node:test";

import { findInputNodes, findSourceNode, numericColumnsOf } from "../src/hooks/useUpstreamDataset.js";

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
  assert.equal(findSourceNode("chart", [csv, pending, chart], connections), pending);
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
