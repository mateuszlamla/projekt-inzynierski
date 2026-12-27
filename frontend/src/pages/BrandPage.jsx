import { useEffect, useRef, useState } from "react";
import { selectVisibleBrand, useBrandStore } from "../store/useBrandStore";
import { isHexColor } from "../utils/brandColors";

const MAX_LOGO_BYTES = 1024 * 1024;
const LOGO_TYPES = ["image/png", "image/jpeg"];
const SUGGESTED_COLORS = ["#0f766e", "#1d4ed8", "#7c3aed", "#be123c", "#ea580c", "#eab308", "#1e293b"];
// Kolor startowy próbnika, gdy marka nie ma jeszcze własnego (domyślny fiolet aplikacji)
const DEFAULT_COLOR = "#9810fa";

const INPUT_CLASS =
  "w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-brand-500";
const LABEL_CLASS = "block text-sm font-semibold text-slate-700";
const SECONDARY_BUTTON_CLASS =
  "px-3 py-2 text-sm font-medium rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-slate-700 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed";

export default function BrandPage() {
  const { draft, fonts, edit, setLogo, discard, save, reset } = useBrandStore();
  const brand = useBrandStore(selectVisibleBrand);
  // Tekst w trakcie wpisywania koloru; null: pole pokazuje kolor marki
  const [colorText, setColorText] = useState(null);
  const [status, setStatus] = useState(null);
  const [isBusy, setIsBusy] = useState(false);
  const [isConfirmingReset, setIsConfirmingReset] = useState(false);
  const fileInputRef = useRef(null);

  // Wyjście z panelu bez zapisu przywraca zapisaną markę
  useEffect(() => discard, [discard]);

  const change = (changes) => {
    setStatus(null);
    edit(changes);
  };

  const changeColor = (color) => {
    setColorText(null);
    change({ primary_color: color });
  };

  const typeColor = (text) => {
    const value = text.trim();
    if (value === "") changeColor(null);
    else if (isHexColor(value)) changeColor(value.toLowerCase());
    else setColorText(text);
  };

  const chooseLogo = (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!LOGO_TYPES.includes(file.type)) {
      setStatus({ error: "Logo musi być plikiem PNG lub JPG." });
    } else if (file.size > MAX_LOGO_BYTES) {
      setStatus({ error: "Logo może mieć najwyżej 1 MB." });
    } else {
      setStatus(null);
      setLogo(file);
    }
  };

  const run = async (action, message) => {
    setIsBusy(true);
    setStatus(null);
    try {
      await action();
      setColorText(null);
      setStatus({ message });
    } catch (error) {
      setStatus({ error: error.message || "Nie udało się zapisać marki." });
    } finally {
      setIsBusy(false);
      setIsConfirmingReset(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto bg-page font-sans text-slate-800">
      <div className="max-w-5xl mx-auto p-6 space-y-5">
        <div>
          <h1 className="text-xl font-bold">Panel marki</h1>
          <p className="text-sm text-slate-500 mt-1">
            Zmiany widać od razu w całej aplikacji. Po zapisaniu obejmą też raporty PDF.
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 items-start">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              run(save, "Zapisano markę.");
            }}
            className="bg-white border border-slate-200 rounded-xl shadow-xs p-5 space-y-5"
          >
            <label className="block space-y-1">
              <span className={LABEL_CLASS}>Nazwa firmy</span>
              <input
                type="text"
                maxLength={80}
                value={brand.name}
                placeholder="DataFlow Builder"
                onChange={(e) => change({ name: e.target.value })}
                className={INPUT_CLASS}
              />
            </label>

            <div className="space-y-2">
              <span className={LABEL_CLASS}>Logo</span>
              <div className="flex items-center gap-3 flex-wrap">
                {brand.logo_url && (
                  <img
                    src={brand.logo_url}
                    alt="Logo marki"
                    className="h-14 max-w-[180px] object-contain rounded-lg bg-paper p-2 border border-slate-200"
                  />
                )}
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className={SECONDARY_BUTTON_CLASS}
                >
                  {brand.logo_url ? "Zmień logo" : "Wybierz logo"}
                </button>
                {brand.logo_url && (
                  <button
                    type="button"
                    onClick={() => {
                      setStatus(null);
                      setLogo(null);
                    }}
                    className="text-sm text-red-600 hover:underline cursor-pointer"
                  >
                    Usuń
                  </button>
                )}
                <input
                  ref={fileInputRef}
                  type="file"
                  accept={LOGO_TYPES.join(",")}
                  onChange={chooseLogo}
                  aria-label="Plik logo"
                  className="hidden"
                />
              </div>
              <p className="text-xs text-slate-500">PNG lub JPG, do 1 MB.</p>
            </div>

            <div className="space-y-2">
              <span className={LABEL_CLASS}>Kolor główny</span>
              <div className="flex items-center gap-2">
                <input
                  type="color"
                  aria-label="Próbnik koloru"
                  value={brand.primary_color ?? DEFAULT_COLOR}
                  onChange={(e) => changeColor(e.target.value)}
                  className="w-11 h-10 p-1 border border-slate-300 rounded-lg bg-white cursor-pointer"
                />
                <input
                  type="text"
                  aria-label="Kolor w zapisie #rrggbb"
                  value={colorText ?? brand.primary_color ?? ""}
                  placeholder="domyślny"
                  onChange={(e) => typeColor(e.target.value)}
                  className={`${INPUT_CLASS} font-mono max-w-36`}
                />
                {brand.primary_color && (
                  <button
                    type="button"
                    onClick={() => changeColor(null)}
                    className="text-sm text-slate-500 hover:underline cursor-pointer"
                  >
                    Domyślny
                  </button>
                )}
              </div>
              {colorText !== null && (
                <p className="text-xs text-red-600">Wpisz kolor w postaci #rrggbb, np. #1d4ed8.</p>
              )}
              <div className="flex gap-2">
                {SUGGESTED_COLORS.map((color) => (
                  <button
                    key={color}
                    type="button"
                    title={color}
                    aria-label={`Kolor ${color}`}
                    onClick={() => changeColor(color)}
                    style={{ backgroundColor: color }}
                    className={`w-7 h-7 rounded-full border border-slate-300 cursor-pointer ${
                      brand.primary_color === color ? "ring-2 ring-slate-400" : ""
                    }`}
                  />
                ))}
              </div>
            </div>

            <label className="block space-y-1">
              <span className={LABEL_CLASS}>Czcionka</span>
              <select
                value={brand.font ?? ""}
                onChange={(e) => change({ font: e.target.value || null })}
                className={INPUT_CLASS}
              >
                <option value="">Domyślna</option>
                {fonts.map((font) => (
                  <option key={font.value} value={font.value}>
                    {font.label}
                  </option>
                ))}
              </select>
            </label>

            {status?.error && (
              <p className="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">
                {status.error}
              </p>
            )}
            {status?.message && (
              <p className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg text-sm text-emerald-800">
                {status.message}
              </p>
            )}

            <div className="flex items-center gap-2 flex-wrap pt-1">
              <button
                type="submit"
                disabled={isBusy || !draft || colorText !== null}
                className="px-4 py-2 text-sm font-semibold rounded-lg bg-brand hover:bg-brand-hover text-on-brand cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isBusy ? "Zapisywanie..." : "Zapisz markę"}
              </button>
              <button
                type="button"
                disabled={isBusy || (!draft && colorText === null)}
                onClick={() => {
                  setColorText(null);
                  setStatus(null);
                  discard();
                }}
                className={SECONDARY_BUTTON_CLASS}
              >
                Cofnij zmiany
              </button>
              {isConfirmingReset ? (
                <span className="flex items-center gap-2 text-sm">
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => run(reset, "Przywrócono wygląd domyślny.")}
                    className="px-3 py-2 font-medium rounded-lg bg-red-100 text-red-700 cursor-pointer"
                  >
                    Tak, usuń markę
                  </button>
                  <button
                    type="button"
                    onClick={() => setIsConfirmingReset(false)}
                    className="text-slate-500 hover:underline cursor-pointer"
                  >
                    Anuluj
                  </button>
                </span>
              ) : (
                <button
                  type="button"
                  disabled={isBusy}
                  onClick={() => setIsConfirmingReset(true)}
                  className="px-2 py-2 text-sm text-slate-500 hover:text-slate-700 hover:underline cursor-pointer"
                >
                  Przywróć domyślny wygląd
                </button>
              )}
            </div>
          </form>

          <div className="space-y-5">
            <InterfacePreview />
            <ReportPreview brand={brand} />
          </div>
        </div>
      </div>
    </div>
  );
}

function InterfacePreview() {
  return (
    <section className="bg-white border border-slate-200 rounded-xl shadow-xs p-5 space-y-3">
      <h2 className="text-sm font-semibold text-slate-700">Elementy aplikacji</h2>
      <div className="flex items-center gap-2 flex-wrap text-sm font-medium">
        <span className="px-3 py-1.5 rounded-lg bg-brand text-on-brand">Przycisk</span>
        <span className="px-3 py-1.5 rounded-lg bg-brand-50 text-brand-700 border border-brand-200">
          Przycisk dodatkowy
        </span>
        <span className="px-2 py-0.5 rounded-full text-xs bg-brand-100 text-brand-700">Etykieta</span>
        <span className="text-brand-600">Tekst w kolorze marki</span>
      </div>
    </section>
  );
}

/** Uproszczony nagłówek raportu. PDF jest zawsze jasny, niezależnie od motywu aplikacji. */
function ReportPreview({ brand }) {
  return (
    <section className="bg-white border border-slate-200 rounded-xl shadow-xs p-5 space-y-3">
      <h2 className="text-sm font-semibold text-slate-700">Nagłówek raportu PDF</h2>
      <div className="always-light bg-paper text-slate-900 rounded-lg border border-slate-200 p-5">
        {(brand.logo_url || brand.name) && (
          <div className="flex items-center gap-3 mb-4 font-bold">
            {brand.logo_url && (
              <img src={brand.logo_url} alt="" className="max-h-10 max-w-[160px] object-contain" />
            )}
            {brand.name && <span>{brand.name}</span>}
          </div>
        )}
        {/* Raport bez własnego koloru marki jest turkusowy, a nie fioletowy jak aplikacja */}
        <div className={brand.primary_color ? "text-brand-700" : "text-teal-700"}>
          <p className="text-[10px] uppercase tracking-wider">Raport z analizy danych</p>
          <p className="text-xl font-bold text-slate-900">Tytuł raportu</p>
          <div
            className={`my-3 border-b-2 ${brand.primary_color ? "border-brand" : "border-teal-700"}`}
          />
          <p className="font-bold">1. Statystyki opisowe</p>
        </div>
      </div>
    </section>
  );
}
