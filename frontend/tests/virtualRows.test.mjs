import assert from "node:assert/strict";
import { test } from "node:test";
import {
  MAX_SCROLL_HEIGHT,
  firstRowAt,
  pagesFor,
  scrollRange,
  scrollTopFor,
} from "../src/components/common/virtualRows.js";

test("koniec paska pokazuje ostatnie wiersze, także w ogromnym zbiorze", () => {
  for (const total of [50, 1000, 32_000_000]) {
    // Rzeczywisty zakres paska bywa trochę krótszy niż wysokość wypełniacza
    const max = scrollRange(total, 10) - 14;
    assert.equal(firstRowAt(max, max, total, 10), total - 10);
    assert.equal(firstRowAt(0, max, total, 10), 0);
  }
  assert.equal(scrollRange(32_000_000, 10), MAX_SCROLL_HEIGHT);
});

test("skok do wiersza trafia dokładnie w ten wiersz", () => {
  for (const row of [0, 1, 12_345_678, 31_999_990]) {
    const top = scrollTopFor(row, MAX_SCROLL_HEIGHT, 32_000_000, 10);
    assert.equal(firstRowAt(top, MAX_SCROLL_HEIGHT, 32_000_000, 10), row);
  }
});

test("mały albo pusty zbiór nie przewija się", () => {
  assert.equal(scrollRange(3, 10), 0);
  assert.equal(firstRowAt(500, 0, 3, 10), 0);
  assert.deepEqual(pagesFor(0, 10, 0), [0]);
});

test("widok na granicy stron pobiera obie", () => {
  assert.deepEqual(pagesFor(195, 10, 1000), [0, 1]);
  assert.deepEqual(pagesFor(995, 10, 1000), [4]);
});
