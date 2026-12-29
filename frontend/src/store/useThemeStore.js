import { create } from "zustand";

const root = document.documentElement;

function remember(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Zablokowane localStorage: wybór działa do odświeżenia strony
  }
}

// Motyw i kontrast początkowy ustawia skrypt w index.html, zanim strona się narysuje
export const useThemeStore = create((set, get) => ({
  theme: root.dataset.theme === "dark" ? "dark" : "light",
  highContrast: root.dataset.contrast === "high",

  toggleTheme: () => {
    const theme = get().theme === "dark" ? "light" : "dark";
    root.dataset.theme = theme;
    remember("theme", theme);
    set({ theme });
  },

  toggleContrast: () => {
    const highContrast = !get().highContrast;
    const contrast = highContrast ? "high" : "normal";
    root.dataset.contrast = contrast;
    remember("contrast", contrast);
    set({ highContrast });
  },
}));
