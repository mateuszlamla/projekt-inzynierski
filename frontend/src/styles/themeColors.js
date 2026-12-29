import plugin from "tailwindcss/plugin";

// Motyw ciemny bez klas `dark:` w komponentach: jasne odcienie palety mają tu drugi kolor.
// O wyborze decyduje color-scheme ustawione w index.css, np. bg-white to biel albo slate-900.
//
// Zmieniają się tylko odcienie używane na jasnych powierzchniach (tła 50-300, teksty 500-900,
// obramowania 100-300). Ciemne tła i jasne teksty zostają, więc nawigacja, paleta węzłów
// i edytor kodu wyglądają tak samo w obu motywach.
//
// Wysoki kontrast działa w obu motywach: kolor z rolą ("tekst", "obramowanie") najpierw szuka
// zmiennej --hc-*, a te istnieją tylko przy data-contrast="high".

const ACCENTS = [
  "brand",
  "red", "orange", "amber", "yellow", "lime", "green", "emerald", "teal", "cyan",
  "sky", "blue", "indigo", "violet", "purple", "fuchsia", "pink", "rose",
];

const color = (name) => `var(--color-${name})`;
const pair = (light, dark) => `light-dark(${light}, ${dark})`;

// shades: { odcień jasny: odcień w motywie ciemnym }
const scale = (name, shades) =>
  Object.fromEntries(
    Object.entries(shades).map(([light, dark]) => [
      light,
      light === String(dark)
        ? color(`${name}-${light}`)
        : pair(color(`${name}-${light}`), color(`${name}-${dark}`)),
    ]),
  );

const accents = (makeShades) =>
  Object.fromEntries(ACCENTS.map((name) => [name, makeShades(name)]));

// Kolory wysokiego kontrastu, dobrane tak, żeby tekst miał co najmniej 7:1 (WCAG AAA)
const HIGH_CONTRAST = {
  "--hc-surface": pair("#fff", "#000"),
  "--hc-surface-dark": "#000",
  "--hc-text": pair("#000", "#fff"),
  "--hc-text-muted": pair(color("slate-800"), color("slate-200")),
  // Tło nieaktywnych przycisków z białym napisem
  "--hc-disabled": color("slate-600"),
  "--hc-border": pair(color("slate-600"), color("slate-400")),
  ...Object.fromEntries(
    ACCENTS.flatMap((name) => [
      [`--hc-text-${name}`, pair(color(`${name}-900`), color(`${name}-200`))],
      [`--hc-border-${name}`, pair(color(`${name}-800`), color(`${name}-300`))],
      [`--hc-tint-${name}`, pair(color(`${name}-100`), color(`${name}-950`))],
      [`--hc-solid-${name}`, color(`${name}-800`)],
      [`--hc-solid-hover-${name}`, color(`${name}-900`)],
    ]),
  ),
  // Żółte przyciski mają ciemny napis, więc w jasnym motywie tło zostaje jasne
  "--hc-solid-yellow": pair(color("yellow-300"), color("yellow-800")),
  "--hc-solid-hover-yellow": pair(color("yellow-400"), color("yellow-900")),
};

/** Dokłada do odcieni wersję wysokiego kontrastu. roles: { nazwa zmiennej --hc-*: [odcienie] } */
const withContrast = (shades, roles) => {
  const result = { ...shades };
  for (const [variable, keys] of Object.entries(roles)) {
    for (const key of keys) result[key] = `var(--hc-${variable}, ${shades[key]})`;
  }
  return result;
};

const same = (...shades) => Object.fromEntries(shades.map((shade) => [shade, shade]));

const gradients = {
  white: pair(color("white"), color("slate-900")),
  slate: {
    ...scale("slate", { 100: 800, 200: 700, 300: 600 }),
    // Między tłem strony (950) a kartą (900)
    50: pair(color("slate-50"), "color-mix(in oklab, var(--color-slate-950), var(--color-slate-900))"),
  },
  ...accents((name) => scale(name, { 50: 950, 100: 900, 200: 800, 300: 700 })),
};

const backgrounds = {
  white: `var(--hc-surface, ${gradients.white})`,
  slate: withContrast(
    { ...gradients.slate, ...scale("slate", same(400, 900, 950)) },
    { surface: [50], disabled: [400], "surface-dark": [900, 950] },
  ),
  ...accents((name) =>
    withContrast(
      { ...gradients[name], ...scale(name, same(500, 600, 700)) },
      {
        // Żółte przyciski mają ciemny napis, więc nieaktywne zostają żółte
        ...(name !== "yellow" && { disabled: [300] }),
        [`tint-${name}`]: [50, 100],
        [`solid-${name}`]: [500, 600],
        [`solid-hover-${name}`]: [700],
      },
    ),
  ),
};

const texts = {
  slate: withContrast(
    scale("slate", { ...same(300, 400), 500: 400, 600: 300, 700: 200, 800: 100, 900: 50 }),
    { "text-muted": [300, 400, 500], text: [600, 700, 800, 900] },
  ),
  ...accents((name) =>
    withContrast(
      scale(name, { ...same(200, 300, 400, 500), 600: 400, 700: 300, 800: 200, 900: 100 }),
      { [`text-${name}`]: [200, 300, 400, 500, 600, 700, 800, 900] },
    ),
  ),
};

const borders = {
  slate: withContrast(
    scale("slate", { 100: 800, 200: 700, 300: 600, ...same(400, 500, 700, 800) }),
    { border: [100, 200, 300, 400, 500, 700, 800] },
  ),
  ...accents((name) =>
    withContrast(
      scale(name, { 100: 900, 200: 800, 300: 700, ...same(400, 500, 600, 800) }),
      { [`border-${name}`]: [100, 200, 300, 400, 500, 600, 800] },
    ),
  ),
};

// Panele ciemne w obu motywach (nawigacja, paleta węzłów, edytor kodu). W wysokim kontraście
// dostają color-scheme: dark, żeby wspólne klasy tekstu dobrały na nich jasny kolor.
const DARK_PANELS = [
  "bg-slate-800", "bg-slate-900", "bg-slate-900/80", "bg-slate-900/90", "bg-slate-950", "bg-slate-950/80",
].map((name) => `[class~="${name}"]`);

const ROOT = ':root[data-contrast="high"]';

export default plugin(
  ({ addBase }) => {
    addBase({
      // Powtórzone na panelach: build produkcyjny rozstrzyga light-dark() tam, gdzie jest zmienna
      [`${ROOT}, ${ROOT} :is(${DARK_PANELS.join(", ")})`]: HIGH_CONTRAST,
      [`${ROOT} :is(${DARK_PANELS.join(", ")})`]: { "color-scheme": "dark" },
      // Podgląd wydruku ma wyglądać jak wydruk
      [`${ROOT} .always-light`]: Object.fromEntries(
        Object.keys(HIGH_CONTRAST).map((variable) => [variable, "initial"]),
      ),
    });
  },
  {
    theme: {
      extend: {
        backgroundColor: backgrounds,
        gradientColorStops: gradients,
        textColor: texts,
        borderColor: borders,
      },
    },
  },
);
