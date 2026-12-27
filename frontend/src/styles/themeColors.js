import plugin from "tailwindcss/plugin";

// Motyw ciemny bez klas `dark:` w komponentach: jasne odcienie palety mają tu drugi kolor.
// O wyborze decyduje color-scheme ustawione w index.css, np. bg-white to biel albo slate-900.
//
// Zmieniają się tylko odcienie używane na jasnych powierzchniach (tła 50-300, teksty 500-900,
// obramowania 100-300). Ciemne tła i jasne teksty zostają, więc nawigacja, paleta węzłów
// i edytor kodu wyglądają tak samo w obu motywach.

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
      pair(color(`${name}-${light}`), color(`${name}-${dark}`)),
    ]),
  );

const accents = (shades) =>
  Object.fromEntries(ACCENTS.map((name) => [name, scale(name, shades)]));

const slateBackgrounds = {
  ...scale("slate", { 100: 800, 200: 700, 300: 600 }),
  // Między tłem strony (950) a kartą (900)
  50: pair(color("slate-50"), "color-mix(in oklab, var(--color-slate-950), var(--color-slate-900))"),
};

const surfaces = {
  white: pair(color("white"), color("slate-900")),
  slate: slateBackgrounds,
  ...accents({ 50: 950, 100: 900, 200: 800, 300: 700 }),
};

export default plugin(() => {}, {
  theme: {
    extend: {
      backgroundColor: surfaces,
      gradientColorStops: surfaces,
      textColor: {
        slate: scale("slate", { 500: 400, 600: 300, 700: 200, 800: 100, 900: 50 }),
        ...accents({ 600: 400, 700: 300, 800: 200, 900: 100 }),
      },
      borderColor: {
        slate: scale("slate", { 100: 800, 200: 700, 300: 600 }),
        ...accents({ 100: 900, 200: 800, 300: 700 }),
      },
    },
  },
});
