import { useEffect, useRef, useState } from "react";
import { datasetApi } from "../../api/datasets";
import {
  PAGE_SIZE,
  ROW_HEIGHT,
  firstRowAt,
  pagesFor,
  scrollRange,
  scrollTopFor,
} from "./virtualRows";

const VISIBLE_ROWS = 10;
const HEADER_HEIGHT = 76;
// Miejsce na poziomy pasek przewijania, żeby nie zasłaniał ostatniego wiersza
const VIEWPORT_HEIGHT = HEADER_HEIGHT + VISIBLE_ROWS * ROW_HEIGHT + 16;
const MAX_CACHED_PAGES = 20;

const format = (value) =>
  typeof value === "number" ? value.toLocaleString("pl-PL") : String(value);

function ColumnProfile({ profile, type }) {
  return (
    <div className="text-[11px] font-normal text-slate-500 leading-4">
      <div>{type}</div>
      <div>
        {profile
          ? `puste: ${format(profile.null_count)} · unikalne: ${format(profile.unique_count)}`
          : "liczę profil…"}
      </div>
      <div>
        {profile && profile.min !== null
          ? `min ${format(profile.min)} · max ${format(profile.max)}`
          : "\u00a0"}
      </div>
    </div>
  );
}

/** Cały zbiór w tabeli z profilem kolumn. Zmiana zbioru wymaga nowego `key`. */
export function DataTable({ fileId }) {
  const [pages, setPages] = useState(new Map());
  const [meta, setMeta] = useState(null);
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState(null);
  const [first, setFirst] = useState(0);
  const requested = useRef(new Set());
  const scroller = useRef(null);
  // Pozycja ustawiona skokiem: jej zdarzenie scroll nie może zmienić wiersza
  const jumpedTo = useRef(null);

  const total = meta?.total_rows ?? 0;

  useEffect(() => {
    let active = true;
    datasetApi
      .getProfile(fileId)
      .then((data) => active && setProfile(data))
      // Bez profilu tabela nadal działa
      .catch(() => active && setProfile({}));
    return () => {
      active = false;
    };
  }, [fileId]);

  useEffect(() => {
    const missing = pagesFor(first, VISIBLE_ROWS, meta ? total : 0).filter(
      (page) => !requested.current.has(page),
    );
    if (missing.length === 0) return undefined;

    // Opóźnienie: przeciąganie paska nie wysyła żądania dla każdej mijanej strony
    const timer = setTimeout(() => {
      missing.forEach(async (page) => {
        requested.current.add(page);
        try {
          const data = await datasetApi.getViewData(fileId, PAGE_SIZE, page * PAGE_SIZE);
          setMeta(data);
          setPages((current) => {
            const next = new Map(current).set(page, data.data);
            while (next.size > MAX_CACHED_PAGES) {
              const oldest = next.keys().next().value;
              next.delete(oldest);
              requested.current.delete(oldest);
            }
            return next;
          });
        } catch (e) {
          requested.current.delete(page);
          setError(typeof e.message === "string" ? e.message : "Błąd pobierania danych");
        }
      });
    }, 80);
    return () => clearTimeout(timer);
  }, [fileId, first, meta, total]);

  const jumpTo = (event) => {
    event.preventDefault();
    const row = Number(new FormData(event.target).get("row"));
    if (!Number.isFinite(row) || row < 1) return;
    const target = Math.min(Math.trunc(row) - 1, Math.max(total - VISIBLE_ROWS, 0));
    const element = scroller.current;
    const maxScroll = element.scrollHeight - element.clientHeight;
    element.scrollTop = scrollTopFor(target, maxScroll, total, VISIBLE_ROWS);
    jumpedTo.current = element.scrollTop;
    setFirst(target);
  };

  const onScroll = (event) => {
    const { scrollTop, scrollHeight, clientHeight } = event.target;
    // Przewijanie w poziomie nie zmienia scrollTop, więc też trafia tutaj
    if (scrollTop === jumpedTo.current) return;
    jumpedTo.current = null;
    setFirst(firstRowAt(scrollTop, scrollHeight - clientHeight, total, VISIBLE_ROWS));
  };

  if (error) {
    return <p className="text-sm text-rose-600">{error}</p>;
  }
  if (!meta) {
    return <p className="text-sm text-center text-slate-500 p-4">Ładowanie danych...</p>;
  }

  const count = Math.min(VISIBLE_ROWS, total - first);
  const range = scrollRange(total, VISIBLE_ROWS);

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2 text-xs text-slate-600">
        <span className="font-medium">
          {total === 0
            ? "Brak danych"
            : `Wiersze ${format(first + 1)}–${format(first + count)} z ${format(total)}`}
        </span>
        {total > VISIBLE_ROWS && (
          <form onSubmit={jumpTo} className="flex items-center gap-1">
            <input
              name="row"
              type="number"
              min="1"
              max={total}
              placeholder="nr wiersza"
              className="w-28 px-2 py-1 border border-slate-300 rounded bg-white"
            />
            <button className="px-2 py-1 rounded bg-slate-200 hover:bg-slate-300 cursor-pointer">
              Przejdź
            </button>
          </form>
        )}
      </div>

      <div
        ref={scroller}
        onScroll={onScroll}
        className="border border-slate-200 rounded-lg overflow-auto bg-white"
        style={{ height: range > 0 ? VIEWPORT_HEIGHT : undefined }}
      >
        <table className="sticky top-0 min-w-full w-max text-left border-collapse text-sm">
          <thead className="bg-slate-100">
            <tr style={{ height: HEADER_HEIGHT }}>
              {meta.columns.map((column) => (
                <th key={column} className="px-3 py-1 border-b border-slate-200 align-top whitespace-nowrap">
                  <div className="font-semibold text-slate-700">{column}</div>
                  <ColumnProfile profile={profile?.[column]} type={meta.column_types[column]} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Array.from({ length: count }, (_, i) => {
              const index = first + i;
              const row = pages.get(Math.floor(index / PAGE_SIZE))?.[index % PAGE_SIZE];
              return (
                <tr key={index} style={{ height: ROW_HEIGHT }} className="border-b border-slate-100 hover:bg-slate-50">
                  {meta.columns.map((column) => (
                    <td key={column} className="px-3 text-slate-600 whitespace-nowrap max-w-xs truncate">
                      {!row ? (
                        <span className="text-slate-300">…</span>
                      ) : row[column] === null ? (
                        <span className="text-slate-300">null</span>
                      ) : (
                        String(row[column])
                      )}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
        <div style={{ height: range }} />
      </div>
    </div>
  );
}
