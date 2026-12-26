import { useDatasetStore } from "../../../store/useDatasetStore";
import { useEffect, useRef, useState } from "react";
import { reportsApi } from "../../../api/reports";
import {
  AI_STATUS,
  SECTION_STATUS,
  aiDescriptionRequest,
  aiStatus,
  buildReportRequest,
  connectedNodes,
  isAiEdited,
  itemsMissingAi,
  moveItem,
  newTextItem,
  sectionStatus,
  syncReportItems,
  withGeneratedDescription,
} from "../reportSections";

const STATUS_BADGES = {
  [SECTION_STATUS.READY]: {
    label: "Gotowe",
    className: "bg-emerald-100 text-emerald-800",
  },
  [SECTION_STATUS.PENDING]: {
    label: "Najpierw oblicz wynik w tym węźle",
    className: "bg-amber-100 text-amber-800",
  },
  [SECTION_STATUS.UNSUPPORTED]: {
    label: "Ten węzeł nie trafia do raportu",
    className: "bg-slate-100 text-slate-500",
  },
};

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Adres zwalniamy chwilę później, żeby przeglądarka zdążyła rozpocząć pobieranie
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function MoveButtons({ index, count, onMove }) {
  return (
    <div className="flex flex-col">
      <button
        onClick={() => onMove(index, -1)}
        disabled={index === 0}
        className="px-1.5 text-xs text-slate-500 hover:text-slate-900 disabled:opacity-30 cursor-pointer disabled:cursor-not-allowed"
        title="Przesuń wyżej"
      >
        ▲
      </button>
      <button
        onClick={() => onMove(index, 1)}
        disabled={index === count - 1}
        className="px-1.5 text-xs text-slate-500 hover:text-slate-900 disabled:opacity-30 cursor-pointer disabled:cursor-not-allowed"
        title="Przesuń niżej"
      >
        ▼
      </button>
    </div>
  );
}

/**
 * Opis AI sekcji: generowanie przez model, edycja tekstu i ostrzeżenie, gdy wynik węzła
 * zmienił się po wygenerowaniu. Do raportu trafia dokładnie tekst z pola.
 */
function AiDescriptionEditor({ item, sectionReady, status, busy, error, onGenerate, onChange }) {
  const generated = item.aiGeneratedText != null;
  const edited = isAiEdited(item);

  if (!sectionReady) {
    return (
      <p className="text-xs text-slate-500">
        Opis AI można wygenerować po obliczeniu wyniku w tym węźle.
      </p>
    );
  }

  return (
    <div className="space-y-1.5 p-2.5 bg-violet-50 border border-violet-200 rounded-lg">
      {generated && (
        <textarea
          value={item.aiText ?? ""}
          rows={4}
          disabled={busy}
          maxLength={5000}
          placeholder="Pusty opis nie trafi do raportu."
          onChange={(e) => onChange({ aiText: e.target.value })}
          className="w-full px-2.5 py-1.5 text-sm border border-violet-200 rounded bg-white focus:outline-none focus:ring-2 focus:ring-violet-500 disabled:opacity-60"
        />
      )}

      {status === AI_STATUS.STALE && (
        <p className="text-xs text-amber-700">
          Wynik węzła zmienił się po wygenerowaniu opisu. Wygeneruj go ponownie, żeby pasował do
          danych.
        </p>
      )}
      {error && <p className="text-xs text-red-700">{error}</p>}

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
        <button
          onClick={onGenerate}
          disabled={busy}
          className="font-semibold text-violet-700 hover:underline cursor-pointer disabled:opacity-50 disabled:cursor-wait"
        >
          {busy ? "Generowanie opisu..." : generated ? "Wygeneruj ponownie" : "Wygeneruj opis"}
        </button>
        {edited && !busy && (
          <button
            onClick={() => onChange({ aiText: item.aiGeneratedText })}
            className="text-violet-700 hover:underline cursor-pointer"
          >
            Przywróć wersję z modelu
          </button>
        )}
        {generated && (
          <span className="text-violet-600/80">
            Model: {item.aiModel}
            {edited && " · poprawiony"}
          </span>
        )}
      </div>
    </div>
  );
}

export function ReportSettings({ node, connections, nodes, updateNodeData }) {
  // Pusty tytuł oznacza tytuł domyślny z nazwą zbioru danych (widoczny jako podpowiedź w polu)
  const [title, setTitle] = useState(node.data?.title || "");
  const [savedItems, setSavedItems] = useState(node.data?.reportItems || []);
  const [previewHtml, setPreviewHtml] = useState(null);
  const [loading, setLoading] = useState(null); // "preview" | "pdf" | null
  const [errorMsg, setErrorMsg] = useState(null);
  // Opisy AI w trakcie generowania i błędy generowania, według klucza pozycji
  const [aiBusy, setAiBusy] = useState({});
  const [aiErrors, setAiErrors] = useState({});

  const connected = connectedNodes(node.id, nodes, connections);
  const items = syncReportItems(savedItems, connected);
  const datasets = useDatasetStore((s) => s.availableDatasets);
  const request = buildReportRequest(
    title,
    items,
    nodes,
    (id) => datasets.find((d) => d.file_id === id)?.file_name ?? id
  );
  const missingAi = itemsMissingAi(items, nodes);
  const anyAiBusy = Object.keys(aiBusy).length > 0;

  // Aktualne pozycje dla generowania opisów: odpowiedź modelu przychodzi po kilku sekundach,
  // a w tym czasie użytkownik mógł zmienić inne sekcje
  const itemsRef = useRef(items);
  useEffect(() => {
    itemsRef.current = items;
  });

  const saveItems = (nextItems) => {
    itemsRef.current = nextItems;
    setSavedItems(nextItems);
    setPreviewHtml(null);
    updateNodeData?.(node.id, { reportItems: nextItems });
  };

  const updateItem = (key, changes) =>
    saveItems(items.map((item) => (item.key === key ? { ...item, ...changes } : item)));

  const addText = () => saveItems([...items, newTextItem(items)]);

  const generateAi = async (key) => {
    const item = itemsRef.current.find((i) => i.key === key);
    const sourceNode = nodes.find((n) => n.id === item?.nodeId);
    if (!item || !sourceNode) return;

    setAiBusy((busy) => ({ ...busy, [key]: true }));
    setAiErrors((errors) => ({ ...errors, [key]: null }));
    try {
      const result = await reportsApi.generateAiDescription(aiDescriptionRequest(sourceNode));
      const changes = withGeneratedDescription(sourceNode, result);
      saveItems(itemsRef.current.map((i) => (i.key === key ? { ...i, ...changes } : i)));
    } catch (error) {
      console.error("Błąd generowania opisu AI:", error);
      setAiErrors((errors) => ({
        ...errors,
        [key]: error.message || "Nie udało się wygenerować opisu.",
      }));
    } finally {
      setAiBusy((busy) => {
        const next = { ...busy };
        delete next[key];
        return next;
      });
    }
  };

  const regenerateAi = (item) => {
    if (isAiEdited(item) && !window.confirm("Nowy opis zastąpi Twoje poprawki. Kontynuować?")) {
      return;
    }
    generateAi(item.key);
  };

  // Kolejno, żeby nie wysyłać do modelu kilku zapytań naraz
  const generateMissingAi = async () => {
    for (const item of missingAi) {
      await generateAi(item.key);
    }
  };

  const changeTitle = (value) => {
    setTitle(value);
    setPreviewHtml(null);
    updateNodeData?.(node.id, { title: value });
  };

  const runAction = async (action) => {
    setLoading(action);
    setErrorMsg(null);
    try {
      if (action === "preview") {
        setPreviewHtml(await reportsApi.getPreview(request));
      } else {
        const { blob, filename } = await reportsApi.getPdf(request);
        downloadBlob(blob, filename);
      }
    } catch (error) {
      console.error("Błąd generowania raportu:", error);
      setErrorMsg(error.message || "Nie udało się wygenerować raportu.");
    } finally {
      setLoading(null);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="space-y-1">
        <label htmlFor={`report-title-${node.id}`} className="text-sm font-semibold text-slate-700">
          Tytuł raportu
        </label>
        <input
          id={`report-title-${node.id}`}
          type="text"
          value={title}
          placeholder={request.title}
          maxLength={200}
          onChange={(e) => changeTitle(e.target.value)}
          className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-rose-500 bg-white"
        />
      </div>

      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-sm font-semibold text-slate-700">Sekcje raportu</span>
          <button
            onClick={addText}
            className="text-xs text-rose-700 hover:underline cursor-pointer"
          >
            + Dodaj akapit tekstu
          </button>
        </div>

        {items.length === 0 ? (
          <div className="p-4 bg-slate-100 text-slate-600 rounded-lg border border-slate-200 text-sm">
            Podłącz do wejścia tego węzła wykresy lub analizy (np. <strong>Statystyki
            opisowe</strong>), a pojawią się tu jako sekcje raportu.
          </div>
        ) : (
          <ul className="space-y-2">
            {items.map((item, index) => {
              if (item.kind === "text") {
                return (
                  <li
                    key={item.key}
                    className="flex gap-2 p-3 bg-white border border-slate-200 rounded-lg"
                  >
                    <MoveButtons index={index} count={items.length} onMove={(i, o) => saveItems(moveItem(items, i, o))} />
                    <div className="flex-1 space-y-2">
                      <input
                        type="text"
                        value={item.heading}
                        placeholder="Nagłówek akapitu (opcjonalny)"
                        onChange={(e) => updateItem(item.key, { heading: e.target.value })}
                        className="w-full px-2.5 py-1.5 text-sm border border-slate-300 rounded focus:outline-none focus:ring-2 focus:ring-rose-500"
                      />
                      <textarea
                        value={item.content}
                        rows={3}
                        placeholder="Treść. Pusta linia rozpoczyna nowy akapit."
                        onChange={(e) => updateItem(item.key, { content: e.target.value })}
                        className="w-full px-2.5 py-1.5 text-sm border border-slate-300 rounded focus:outline-none focus:ring-2 focus:ring-rose-500"
                      />
                    </div>
                    <button
                      onClick={() => saveItems(items.filter((i) => i.key !== item.key))}
                      className="self-start text-xs text-red-600 hover:underline cursor-pointer"
                    >
                      Usuń
                    </button>
                  </li>
                );
              }

              const sourceNode = nodes.find((n) => n.id === item.nodeId);
              const status = sectionStatus(sourceNode);
              const badge = STATUS_BADGES[status];
              const showAiEditor =
                item.aiDescription && item.include && status !== SECTION_STATUS.UNSUPPORTED;
              return (
                <li
                  key={item.key}
                  className="p-3 bg-white border border-slate-200 rounded-lg space-y-2"
                >
                  <div className="flex items-center gap-2">
                    <MoveButtons index={index} count={items.length} onMove={(i, o) => saveItems(moveItem(items, i, o))} />
                    <label className="flex flex-1 items-center gap-2 text-sm text-slate-700 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={item.include && status !== SECTION_STATUS.UNSUPPORTED}
                        disabled={status === SECTION_STATUS.UNSUPPORTED}
                        onChange={(e) => updateItem(item.key, { include: e.target.checked })}
                        className="accent-rose-600"
                      />
                      {sourceNode.label}
                    </label>
                    {status !== SECTION_STATUS.UNSUPPORTED && (
                      <label
                        className="flex items-center gap-1.5 text-xs text-violet-700 cursor-pointer"
                        title="Krótki opis wyników wygenerowany przez model językowy"
                      >
                        <input
                          type="checkbox"
                          checked={Boolean(item.aiDescription)}
                          disabled={!item.include}
                          onChange={(e) => updateItem(item.key, { aiDescription: e.target.checked })}
                          className="accent-violet-600"
                        />
                        Opis AI
                      </label>
                    )}
                    <span className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${badge.className}`}>
                      {badge.label}
                    </span>
                  </div>
                  {showAiEditor && (
                    <AiDescriptionEditor
                      item={item}
                      sectionReady={status === SECTION_STATUS.READY}
                      status={aiStatus(item, sourceNode)}
                      busy={Boolean(aiBusy[item.key])}
                      error={aiErrors[item.key]}
                      onGenerate={() => regenerateAi(item)}
                      onChange={(changes) => updateItem(item.key, changes)}
                    />
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {missingAi.length > 0 && (
        <div className="flex items-center justify-between gap-3 p-3 bg-violet-50 text-violet-800 text-xs rounded-lg border border-violet-200">
          <span>
            Sekcje z włączonym opisem AI bez tekstu: {missingAi.length}. Bez opisu trafią do
            raportu same wyniki.
          </span>
          <button
            onClick={generateMissingAi}
            disabled={anyAiBusy}
            className="shrink-0 px-3 py-1.5 bg-violet-600 hover:bg-violet-700 disabled:bg-violet-300 text-white font-semibold rounded-lg cursor-pointer disabled:cursor-wait"
          >
            {anyAiBusy ? "Generowanie..." : "Wygeneruj opisy"}
          </button>
        </div>
      )}

      {errorMsg && (
        <div className="p-3 bg-red-50 text-red-700 text-xs rounded-lg border border-red-200">
          {errorMsg}
        </div>
      )}

      <div className="flex gap-2">
        <button
          onClick={() => runAction("preview")}
          disabled={loading !== null || request.sections.length === 0}
          className="flex-1 bg-white hover:bg-rose-50 border border-rose-300 text-rose-700 disabled:opacity-50 font-semibold py-2 rounded-lg transition-colors cursor-pointer disabled:cursor-not-allowed"
        >
          {loading === "preview" ? "Przygotowywanie..." : "Podgląd"}
        </button>
        <button
          onClick={() => runAction("pdf")}
          disabled={loading !== null || request.sections.length === 0}
          className="flex-1 bg-rose-600 hover:bg-rose-700 active:bg-rose-800 disabled:bg-rose-300 text-white font-semibold py-2 rounded-lg transition-colors cursor-pointer disabled:cursor-not-allowed shadow-sm"
        >
          {loading === "pdf" ? "Generowanie PDF..." : "Pobierz PDF"}
        </button>
      </div>
      {request.sections.some((s) => s.ai_description) && (
        <p className="text-xs text-violet-700 -mt-2">
          Opisy AI generuje model językowy i może się w nich pomylić. Sprawdź je i popraw przed
          udostępnieniem raportu.
        </p>
      )}
      {request.sections.length === 0 && items.length > 0 && (
        <p className="text-xs text-slate-500 -mt-2">
          Raport potrzebuje co najmniej jednej gotowej sekcji albo akapitu z treścią.
        </p>
      )}

      {previewHtml && (
        <iframe
          title="Podgląd raportu"
          srcDoc={previewHtml}
          sandbox=""
          className="w-full h-[520px] border border-slate-200 rounded-lg bg-slate-200"
        />
      )}
    </div>
  );
}
