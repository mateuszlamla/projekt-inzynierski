import { create } from "zustand";

const STORAGE_KEY = "theme";

// Motyw początkowy ustawia skrypt w index.html, zanim strona się narysuje
export const useThemeStore = create((set, get) => ({
  theme: document.documentElement.dataset.theme === "dark" ? "dark" : "light",

  toggleTheme: () => {
    const theme = get().theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      // Zablokowane localStorage: motyw działa do odświeżenia strony
    }
    set({ theme });
  },
}));
