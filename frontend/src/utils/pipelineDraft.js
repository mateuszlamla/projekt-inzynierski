/**
 * Szkic planszy w localStorage, żeby przetrwała odświeżenie strony bez klikania „Zapisz”.
 */
import { withoutImages } from "./pipelineGraph.js";

const STORAGE_KEY = "pipelineDraft";
const FIELDS = ["nodes", "edges", "pan", "zoom", "savedId", "savedName", "dirty"];
const DELAY_MS = 500;

export function readDraft() {
  try {
    const draft = JSON.parse(localStorage.getItem(STORAGE_KEY));
    return Array.isArray(draft?.nodes) && Array.isArray(draft.edges) ? draft : {};
  } catch {
    return {};
  }
}

function writeDraft(state) {
  const draft = Object.fromEntries(FIELDS.map((field) => [field, state[field]]));
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(draft));
  } catch {
    try {
      // Za mało miejsca: wykresy trzeba będzie wygenerować ponownie
      const light = { ...draft, nodes: withoutImages(draft.nodes) };
      localStorage.setItem(STORAGE_KEY, JSON.stringify(light));
    } catch (error) {
      console.warn("Nie udało się zapisać szkicu potoku", error);
    }
  }
}

/** Zapisuje szkic chwilę po ostatniej zmianie i przy zamykaniu strony. */
export function keepDraft(store) {
  let timer = null;
  const flush = () => {
    if (timer === null) return;
    clearTimeout(timer);
    timer = null;
    writeDraft(store.getState());
  };
  store.subscribe(() => {
    clearTimeout(timer);
    timer = setTimeout(flush, DELAY_MS);
  });
  window.addEventListener("pagehide", flush);
}
