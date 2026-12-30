import { create } from "zustand";
import { brandApi } from "../api/brand";
import { isHexColor, textOnBrand } from "../utils/brandColors";

const STORAGE_KEY = "brand";
const DEFAULT_TITLE = "DataFlow Builder";
const DEFAULT_ICON = "/favicon.svg";
const EMPTY_BRAND = {
  name: "",
  primary_color: null,
  font: null,
  report_primary_color: null,
  report_font: null,
  logo_url: null,
};

export const FONT_FAMILIES = {
  "dejavu-sans": "'DejaVu Sans', sans-serif",
  "dejavu-serif": "'DejaVu Serif', serif",
  lato: "Lato, sans-serif",
  "open-sans": "'Open Sans Variable', sans-serif",
  roboto: "'Roboto Variable', sans-serif",
};

/**
 * Kolor, czcionka, tytuł karty i ikona całej aplikacji. Nazwę i logo pokazuje BrandMark.
 * Ustawienia raportu (report_*) nie wpływają na wygląd aplikacji.
 */
function applyBrand({ name, primary_color: color, font, logo_url: logoUrl }) {
  const root = document.documentElement;
  const setOrRemove = (property, value) =>
    value ? root.style.setProperty(property, value) : root.style.removeProperty(property);

  const validColor = isHexColor(color) ? color : null;
  root.toggleAttribute("data-brand", Boolean(validColor));
  setOrRemove("--brand-color", validColor);
  setOrRemove("--color-on-brand", validColor && textOnBrand(validColor));
  setOrRemove("--font-sans", FONT_FAMILIES[font]);

  document.title = name || DEFAULT_TITLE;
  const icon = document.querySelector("link[rel=icon]");
  if (icon) {
    icon.removeAttribute("type");
    icon.href = logoUrl || DEFAULT_ICON;
  }
}

// Ostatnia marka z tej przeglądarki, żeby przed odpowiedzią serwera nie mignął wygląd domyślny
function readCachedBrand() {
  try {
    return { ...EMPTY_BRAND, ...JSON.parse(localStorage.getItem(STORAGE_KEY)) };
  } catch {
    return EMPTY_BRAND;
  }
}

function cacheBrand(brand) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(brand));
  } catch {
    // Zablokowane localStorage: marka i tak przyjdzie z serwera
  }
}

const releaseLogoPreview = (draft) => {
  if (draft?.logoFile) URL.revokeObjectURL(draft.logo_url);
};

/**
 * brand: marka zapisana na serwerze
 * draft: niezapisane zmiany z panelu marki, widoczne od razu w aplikacji i podglądzie; null: brak zmian
 */
export const useBrandStore = create((set, get) => {
  const accept = ({ brand, fonts }) => {
    releaseLogoPreview(get().draft);
    cacheBrand(brand);
    set({ brand, fonts, draft: null });
  };

  return {
    brand: readCachedBrand(),
    fonts: [],
    draft: null,

    load: async () => {
      try {
        const { brand, fonts } = await brandApi.get();
        cacheBrand(brand);
        set({ brand, fonts });
      } catch {
        // Bez serwera zostaje ostatnia znana marka, błąd zapisał już klient HTTP
      }
    },

    edit: (changes) => set((s) => ({ draft: { ...(s.draft ?? s.brand), ...changes } })),

    setLogo: (file) => {
      releaseLogoPreview(get().draft);
      get().edit({ logoFile: file, logo_url: file ? URL.createObjectURL(file) : null });
    },

    discard: () => {
      releaseLogoPreview(get().draft);
      set({ draft: null });
    },

    save: async () => {
      const { brand, draft } = get();
      if (!draft) return;
      // Najpierw logo: jeśli serwer je odrzuci, pozostałe zmiany też się nie zapiszą
      if (draft.logoFile) await brandApi.uploadLogo(draft.logoFile);
      else if (!draft.logo_url && brand.logo_url) await brandApi.deleteLogo();
      const { name, primary_color, font, report_primary_color, report_font } = draft;
      accept(
        await brandApi.update({ name, primary_color, font, report_primary_color, report_font }),
      );
    },

    reset: async () => accept(await brandApi.reset()),
  };
});

export const selectVisibleBrand = (state) => state.draft ?? state.brand;

applyBrand(selectVisibleBrand(useBrandStore.getState()));
useBrandStore.subscribe((state) => applyBrand(selectVisibleBrand(state)));
