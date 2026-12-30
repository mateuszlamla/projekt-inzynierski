import assert from "node:assert/strict";
import { test } from "node:test";

import {
  brandInitials,
  contrast,
  isHexColor,
  readableOnWhite,
  textOnBrand,
} from "../src/utils/brandColors.js";

test("rozpoznaje tylko pełny zapis #rrggbb", () => {
  assert.ok(isHexColor("#1D4ed8"));
  for (const value of ["#fff", "1d4ed8", "#1d4ed8;", "red", "", null, undefined]) {
    assert.ok(!isHexColor(value), String(value));
  }
});

test("tekst na kolorze marki jest czytelny", () => {
  assert.equal(textOnBrand("#7c3aed"), "#ffffff");
  assert.equal(textOnBrand("#000000"), "#ffffff");
  assert.equal(textOnBrand("#eab308"), "#0f172a");
  assert.equal(textOnBrand("#ffffff"), "#0f172a");
  for (const color of ["#ff0000", "#00ff00", "#0000ff", "#808080", "#ea580c", "#0ea5e9"]) {
    assert.ok(contrast(color, textOnBrand(color)) >= 4, color);
  }
});

test("tekst raportu w kolorze marki jest czytelny na białym", () => {
  assert.equal(readableOnWhite("#0f766e"), "#0f766e");
  for (const color of ["#ffff00", "#ffffff", "#f59e0b", "#00ff00", "#000000"]) {
    assert.ok(contrast(readableOnWhite(color), "#ffffff") >= 4.5, color);
  }
});

test("inicjały z nazwy firmy", () => {
  assert.equal(brandInitials("Nord Auto Sp. z o.o."), "NA");
  assert.equal(brandInitials("„żabka”"), "Ż");
  assert.equal(brandInitials("  "), "");
});
