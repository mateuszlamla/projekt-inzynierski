/**
 * Matematyka wirtualizowanej tabeli: w DOM są tylko widoczne wiersze, a dane
 * przychodzą z serwera stronami.
 */
export const ROW_HEIGHT = 32;
export const PAGE_SIZE = 200;
// Przeglądarki nie obsłużą elementu o dowolnej wysokości, więc dla dużych
// zbiorów pasek przewijania działa proporcjonalnie
export const MAX_SCROLL_HEIGHT = 8_000_000;

export function scrollRange(total, visible) {
  return Math.min(Math.max(total - visible, 0) * ROW_HEIGHT, MAX_SCROLL_HEIGHT);
}

/**
 * Indeks pierwszego widocznego wiersza dla pozycji paska przewijania.
 * maxScroll to rzeczywisty zakres z DOM (scrollHeight - clientHeight): przy
 * wyliczonym z góry ostatni wiersz bywa nieosiągalny.
 */
export function firstRowAt(scrollTop, maxScroll, total, visible) {
  if (maxScroll <= 0 || total <= visible) return 0;
  const fraction = Math.min(Math.max(scrollTop / maxScroll, 0), 1);
  return Math.round(fraction * (total - visible));
}

/** Pozycja paska, przy której podany wiersz (od 0) jest pierwszy. */
export function scrollTopFor(row, maxScroll, total, visible) {
  const last = Math.max(total - visible, 0);
  if (last === 0) return 0;
  return (Math.min(Math.max(row, 0), last) / last) * maxScroll;
}

/** Numery stron potrzebnych do pokazania wierszy [first, first + count). */
export function pagesFor(first, count, total) {
  if (total === 0) return [0];
  const from = Math.floor(first / PAGE_SIZE);
  const to = Math.floor((Math.min(first + count, total) - 1) / PAGE_SIZE);
  return Array.from({ length: to - from + 1 }, (_, i) => from + i);
}
