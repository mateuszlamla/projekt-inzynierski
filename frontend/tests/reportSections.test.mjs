import assert from "node:assert/strict";
import { test } from "node:test";

import {
  AI_STATUS,
  SECTION_STATUS,
  aiDescriptionRequest,
  aiStatus,
  buildReportRequest,
  connectedNodes,
  defaultReportTitle,
  isAiEdited,
  itemsMissingAi,
  moveItem,
  newTextItem,
  sectionStatus,
  syncReportItems,
  withGeneratedDescription,
} from "../src/components/pipeline/reportSections.js";

const statsRequest = { file_id: "dane.csv", columns: null };
const barRequest = { file_id: "dane.csv", x_col: "region", y_col: "sprzedaz" };

const nodes = [
  { id: "csv", type: "csv", label: "Import CSV", data: { fileId: "dane.csv" } },
  { id: "stats", type: "descriptive_stats", label: "Statystyki", data: { request: statsRequest } },
  { id: "bar", type: "bar_chart", label: "Wykres", data: { request: barRequest } },
  { id: "line", type: "line_chart", label: "Linia", data: {} },
  { id: "report", type: "report", label: "Raport PDF" },
];
const edges = [
  { source: "stats", target: "report" },
  { source: "bar", target: "report" },
  { source: "line", target: "report" },
  { source: "csv", target: "stats" },
];
const nodeItem = (nodeId, include = true) => ({ key: `node-${nodeId}`, kind: "node", nodeId, include });

test("zbiera tylko węzły podłączone do raportu", () => {
  const ids = connectedNodes("report", nodes, edges).map((n) => n.id);
  assert.deepEqual(ids, ["stats", "bar", "line"]);
});

test("dopisuje nowe węzły na końcu i usuwa odłączone", () => {
  const saved = [
    nodeItem("bar"),
    { key: "text-1", kind: "text", heading: "", content: "Wstęp" },
    nodeItem("gone"),
  ];
  const connected = connectedNodes("report", nodes, edges);

  const items = syncReportItems(saved, connected);

  assert.deepEqual(
    items.map((i) => i.nodeId ?? i.key),
    ["bar", "text-1", "stats", "line"],
  );
});

test("status sekcji zależy od zapisanego żądania i typu węzła", () => {
  assert.equal(sectionStatus(nodes[1]), SECTION_STATUS.READY);
  assert.equal(sectionStatus(nodes[3]), SECTION_STATUS.PENDING);
  assert.equal(sectionStatus(nodes[0]), SECTION_STATUS.UNSUPPORTED);
});

test("żądanie raportu zachowuje kolejność i pomija niegotowe pozycje", () => {
  const items = [
    { key: "text-1", kind: "text", heading: " Wstęp ", content: "Opis danych." },
    nodeItem("bar"),
    nodeItem("stats", false),
    nodeItem("line"),
    { key: "text-2", kind: "text", heading: "Pusty", content: "   " },
  ];

  const request = buildReportRequest("  Sprzedaż  ", items, nodes);

  assert.deepEqual(request, {
    title: "Sprzedaż",
    file_id: "dane.csv",
    sections: [
      { type: "text", heading: "Wstęp", content: "Opis danych." },
      { type: "bar_chart", request: barRequest },
    ],
  });
});

test("raport bez sekcji z danymi nie ma zbioru w nagłówku", () => {
  const items = [{ key: "text-1", kind: "text", heading: "", content: "Notatka" }];

  const request = buildReportRequest("", items, nodes);

  assert.equal(request.title, "Raport");
  assert.equal(request.file_id, null);
  assert.equal(request.sections[0].heading, null);
});

test("przesuwa pozycję i nie wychodzi poza listę", () => {
  assert.deepEqual(moveItem(["a", "b", "c"], 2, -1), ["a", "c", "b"]);
  assert.deepEqual(moveItem(["a", "b", "c"], 0, -1), ["a", "b", "c"]);
});

test("nowy akapit dostaje kolejny numer klucza", () => {
  const items = [nodeItem("bar"), { key: "text-3", kind: "text", heading: "", content: "" }];

  assert.equal(newTextItem(items).key, "text-4");
  assert.equal(newTextItem([]).key, "text-1");
});

test("bez własnego tytułu raport dostaje nazwę zbioru danych", () => {
  const request = buildReportRequest("  ", [nodeItem("bar")], nodes);

  assert.equal(request.title, "dane");
  assert.equal(defaultReportTitle(null), "Raport");
});

const barNode = nodes[2];
const generatedBar = () => ({
  ...nodeItem("bar"),
  aiDescription: true,
  ...withGeneratedDescription(barNode, { text: "Opis z modelu.", model: "model-x" }),
});

test("wygenerowany opis AI trafia do żądania jako gotowy tekst", () => {
  const items = [generatedBar(), nodeItem("stats")];

  const request = buildReportRequest("", items, nodes);

  assert.deepEqual(request.sections[0].ai_description, {
    text: "Opis z modelu.",
    model: "model-x",
    edited: false,
  });
  assert.equal("ai_description" in request.sections[1], false);
});

test("poprawiony opis jest oznaczony jako edytowany", () => {
  const item = { ...generatedBar(), aiText: "  Mój opis.  " };

  const [section] = buildReportRequest("", [item], nodes).sections;

  assert.equal(isAiEdited(item), true);
  assert.deepEqual(section.ai_description, { text: "Mój opis.", model: "model-x", edited: true });
});

test("wyłączony albo pusty opis nie trafia do raportu", () => {
  const off = { ...generatedBar(), aiDescription: false };
  const empty = { ...generatedBar(), aiText: "  " };

  for (const item of [off, empty]) {
    const [section] = buildReportRequest("", [item], nodes).sections;
    assert.equal("ai_description" in section, false);
  }
});

test("stan opisu AI zależy od tekstu i wyniku węzła", () => {
  assert.equal(aiStatus(nodeItem("bar"), barNode), AI_STATUS.OFF);
  assert.equal(aiStatus({ ...nodeItem("bar"), aiDescription: true }, barNode), AI_STATUS.MISSING);
  assert.equal(aiStatus(generatedBar(), barNode), AI_STATUS.READY);

  const changedNode = { ...barNode, data: { request: { ...barRequest, y_col: "ilosc" } } };
  assert.equal(aiStatus(generatedBar(), changedNode), AI_STATUS.STALE);
});

test("brakujące opisy tylko dla gotowych sekcji w raporcie", () => {
  const items = [
    { ...nodeItem("bar"), aiDescription: true },
    { ...nodeItem("stats", false), aiDescription: true },
    { ...nodeItem("line"), aiDescription: true },
    generatedBar(),
  ];

  const missing = itemsMissingAi(items, nodes);

  assert.deepEqual(
    missing.map((i) => i.nodeId),
    ["bar"],
  );
});

test("żądanie opisu AI zawiera typ sekcji i wynik węzła", () => {
  assert.deepEqual(aiDescriptionRequest(barNode), {
    section: { type: "bar_chart", request: barRequest },
  });
});

test("przy sekcjach z kilku zbiorów tytuł bierze nazwę wgranego pliku", () => {
  const filtered = {
    ...nodes[2],
    id: "filtered",
    data: { request: { ...nodes[2].data.request, file_id: "filter-1" } },
  };
  const names = { "filter-1": "dane.csv → filtr", "dane.csv": "dane.csv" };

  const request = buildReportRequest(
    "",
    [nodeItem("filtered"), nodeItem("stats")],
    [...nodes, filtered],
    (id) => names[id],
  );

  assert.equal(request.title, "dane");
});

test("nowe węzły wykresów potoku trafiają do raportu jako sekcje typu chart", () => {
  const newChartNodes = [
    {
      id: "sc",
      type: "scatter_chart",
      label: "Punktowy",
      data: { request: { file_id: "dane.csv", chart_type: "scatter", x_col: "a", y_col: "b" } },
    },
    {
      id: "pie",
      type: "pie_chart",
      label: "Kołowy",
      data: { request: { file_id: "dane.csv", chart_type: "pie", x_col: "region", y_col: "b" } },
    },
    {
      id: "hm",
      type: "heatmap_chart",
      label: "Mapa ciepła",
      data: { request: { file_id: "dane.csv", chart_type: "heatmap", x_col: "region", y_col: "a" } },
    },
    {
      id: "box",
      type: "box_chart",
      label: "Pudełkowy",
      data: { request: { file_id: "dane.csv", chart_type: "box", x_col: "region", y_col: "b" } },
    },
  ];

  for (const n of newChartNodes) {
    assert.equal(sectionStatus(n), SECTION_STATUS.READY);
    assert.equal(aiDescriptionRequest(n).section.type, "chart");
  }

  const items = newChartNodes.map((n) => nodeItem(n.id));
  const req = buildReportRequest("Wszystkie wykresy", items, newChartNodes);
  assert.equal(req.sections.length, 4);
  assert.deepEqual(
    req.sections.map((s) => [s.type, s.request.chart_type]),
    [
      ["chart", "scatter"],
      ["chart", "pie"],
      ["chart", "heatmap"],
      ["chart", "box"],
    ],
  );
});
