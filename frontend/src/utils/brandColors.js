const DARK_TEXT = "#0f172a";
const WHITE = "#ffffff";
// Minimalny kontrast tekstu do tła według WCAG 2 (poziom AA)
const MIN_CONTRAST = 4.5;

export const isHexColor = (value) => /^#[0-9a-f]{6}$/i.test(value ?? "");

function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(a, b) {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (light + 0.05) / (dark + 0.05);
}

/** Kolor tekstu na tle marki: biały, a gdy byłby nieczytelny, ten o większym kontraście. */
export function textOnBrand(color) {
  const white = contrast(color, WHITE);
  return white >= MIN_CONTRAST || white >= contrast(color, DARK_TEXT) ? WHITE : DARK_TEXT;
}

/** Kolor tekstu na białej stronie raportu, przyciemniany tak samo jak w backendzie (colors.py). */
export function readableOnWhite(color) {
  for (let percent = 100; ; percent -= 5) {
    const scaled = `#${[1, 3, 5]
      .map((i) => Math.round((parseInt(color.slice(i, i + 2), 16) * percent) / 100))
      .map((c) => c.toString(16).padStart(2, "0"))
      .join("")}`;
    if (percent <= 0 || contrast(scaled, WHITE) >= MIN_CONTRAST) return scaled;
  }
}

/** Inicjały do kafelka zastępującego logo, np. "Nord Auto" -> "NA". */
export function brandInitials(name) {
  const words = name.match(/[\p{L}\p{N}]+/gu) ?? [];
  return words.slice(0, 2).map((word) => [...word][0].toUpperCase()).join("");
}
