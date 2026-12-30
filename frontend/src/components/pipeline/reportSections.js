/**
 * Logika węzła raportu: które podłączone węzły trafiają do raportu, w jakiej kolejności
 * i jak z nich zbudować żądanie dla POST /api/reports/pdf.
 */

// Typ węzła potoku -> typ sekcji raportu w backendzie
export const REPORTABLE_NODE_TYPES = {
  bar_chart: "bar_chart",
  line_chart: "line_chart",
  scatter_chart: "chart",
  pie_chart: "chart",
  heatmap_chart: "chart",
  box_chart: "chart",
  descriptive_stats: "descriptive",
  linear_regression: "regression",
  correlation: "correlation",
  t_test: "t_test",
  chi_square: "chi_square",
  outliers: "outliers",
  kmeans: "kmeans",
  pca: "pca",
};

// Stan sekcji widoczny w ustawieniach raportu
export const SECTION_STATUS = {
  READY: "ready", // węzeł ma zapisane żądanie, sekcja trafi do raportu
  PENDING: "pending", // węzeł jeszcze nie został obliczony
  UNSUPPORTED: "unsupported", // tego typu węzła nie da się umieścić w raporcie
};

export function connectedNodes(reportNodeId, nodes, edges) {
  return edges
    .filter((e) => e.target === reportNodeId)
    .map((e) => nodes.find((n) => n.id === e.source))
    .filter(Boolean);
}

/**
 * Lista pozycji raportu: zapisana kolejność i ustawienia użytkownika, uzupełniona
 * o nowo podłączone węzły (na końcu) i bez węzłów, które zostały odłączone.
 * Pozycja węzła: { key, kind: "node", nodeId, include, aiDescription, ...pola opisu AI }
 *   aiDescription: czy sekcja ma mieć opis AI
 *   aiText: opis widoczny w raporcie (po poprawkach użytkownika)
 *   aiGeneratedText, aiModel: opis w wersji z modelu i nazwa modelu
 *   aiRequestKey: wynik węzła, dla którego opis został wygenerowany
 * Akapit tekstu: { key, kind: "text", heading, content }
 */
export function syncReportItems(savedItems, connected) {
  const connectedIds = new Set(connected.map((n) => n.id));
  const kept = (savedItems || []).filter(
    (item) => item.kind === "text" || connectedIds.has(item.nodeId),
  );
  const knownIds = new Set(kept.filter((i) => i.kind === "node").map((i) => i.nodeId));
  const added = connected
    .filter((n) => !knownIds.has(n.id))
    .map((n) => ({ key: `node-${n.id}`, kind: "node", nodeId: n.id, include: true }));
  return [...kept, ...added];
}

// Nowy akapit tekstu z kluczem o numerze większym niż wszystkie dotychczasowe
export function newTextItem(items) {
  const numbers = items
    .filter((i) => i.kind === "text")
    .map((i) => Number(i.key.replace("text-", "")) || 0);
  const next = Math.max(0, ...numbers) + 1;
  return { key: `text-${next}`, kind: "text", heading: "", content: "" };
}

export function sectionStatus(node) {
  if (!REPORTABLE_NODE_TYPES[node.type]) return SECTION_STATUS.UNSUPPORTED;
  return node.data?.request ? SECTION_STATUS.READY : SECTION_STATUS.PENDING;
}

// Stan opisu AI pozycji węzła
export const AI_STATUS = {
  OFF: "off", // sekcja nie ma mieć opisu
  MISSING: "missing", // opis włączony, ale jeszcze bez tekstu
  STALE: "stale", // wynik węzła zmienił się po wygenerowaniu opisu
  READY: "ready",
};

// Opis jest aktualny, dopóki węzeł ma to samo żądanie co w chwili generowania
export function requestKey(request) {
  return JSON.stringify(request ?? null);
}

export function aiStatus(item, node) {
  if (!item.aiDescription) return AI_STATUS.OFF;
  if (!item.aiText?.trim()) return AI_STATUS.MISSING;
  const request = node?.data?.request;
  if (request && item.aiRequestKey !== requestKey(request)) return AI_STATUS.STALE;
  return AI_STATUS.READY;
}

// Treść żądania POST /api/reports/ai-description dla węzła z obliczonym wynikiem
export function aiDescriptionRequest(node) {
  return { section: { type: REPORTABLE_NODE_TYPES[node.type], request: node.data.request } };
}

// Zmiany pozycji po wygenerowaniu opisu; poprzednie poprawki użytkownika są zastępowane
export function withGeneratedDescription(node, { text, model }) {
  return {
    aiText: text,
    aiGeneratedText: text,
    aiModel: model,
    aiRequestKey: requestKey(node.data.request),
  };
}

export function isAiEdited(item) {
  return item.aiGeneratedText != null && item.aiText !== item.aiGeneratedText;
}

// Sekcje trafiające do raportu, które mają włączony opis AI, ale jeszcze bez tekstu
export function itemsMissingAi(items, nodes) {
  return items.filter((item) => {
    if (item.kind !== "node" || !item.include) return false;
    const node = nodes.find((n) => n.id === item.nodeId);
    return (
      node &&
      sectionStatus(node) === SECTION_STATUS.READY &&
      aiStatus(item, node) === AI_STATUS.MISSING
    );
  });
}

export function moveItem(items, index, offset) {
  const target = index + offset;
  if (target < 0 || target >= items.length) return items;
  const next = [...items];
  [next[index], next[target]] = [next[target], next[index]];
  return next;
}

/**
 * Żądanie raportu z pozycji w ustalonej kolejności. Pomija wyłączone węzły, węzły
 * jeszcze nieobliczone lub nieobsługiwane oraz puste akapity.
 */
// Tytuł używany, gdy użytkownik nie wpisał własnego: sama nazwa zbioru bez rozszerzenia,
// bo nad tytułem w PDF jest już podpis „Raport z analizy danych”
export function defaultReportTitle(fileName) {
  // Podkreślenia na spacje, żeby długa nazwa łamała się między słowami
  return fileName ? fileName.replace(/\.(csv|json)$/i, "").replace(/_/g, " ") : "Raport";
}

export function buildReportRequest(title, items, nodes, datasetName = (id) => id) {
  const sections = [];
  for (const item of items) {
    if (item.kind === "text") {
      if (item.content?.trim()) {
        sections.push({
          type: "text",
          heading: item.heading?.trim() || null,
          content: item.content,
        });
      }
      continue;
    }

    const node = nodes.find((n) => n.id === item.nodeId);
    if (!item.include || !node || sectionStatus(node) !== SECTION_STATUS.READY) continue;
    const section = { type: REPORTABLE_NODE_TYPES[node.type], request: node.data.request };
    // Opis idzie jako gotowy tekst: podgląd i PDF pokazują to samo i nie wołają modelu
    if (aiStatus(item, node) !== AI_STATUS.OFF && item.aiText?.trim()) {
      section.ai_description = {
        text: item.aiText.trim(),
        model: item.aiModel ?? null,
        edited: isAiEdited(item),
      };
    }
    sections.push(section);
  }

  // Nagłówek raportu opisuje zbiór danych pierwszej sekcji z wynikami
  const firstWithData = sections.find((s) => s.request?.file_id);
  const fileId = firstWithData?.request.file_id ?? null;
  // Sekcje z różnych zbiorów (np. przed i po filtrze): tytuł bierze nazwy wgranych plików,
  // żeby nie sugerował, że cały raport dotyczy jednego z wariantów
  const fileIds = [...new Set(sections.map((s) => s.request?.file_id).filter(Boolean))];
  const names = fileIds.map(datasetName);
  const titleName = [...new Set(names.map((n) => n.split(" → ")[0]))]
    .map(defaultReportTitle)
    .join(", ");
  return {
    title: title?.trim() || titleName || defaultReportTitle(),
    file_id: fileId,
    sections,
  };
}
