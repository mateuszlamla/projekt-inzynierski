/** „1 wiersz”, „3 wiersze”, „12 wierszy”. */
export function rowsLabel(count) {
  const last = count % 10;
  const tens = count % 100;
  const few = last >= 2 && last <= 4 && (tens < 12 || tens > 14);
  const word = count === 1 ? "wiersz" : few ? "wiersze" : "wierszy";
  return `${count.toLocaleString("pl-PL")} ${word}`;
}
