import assert from "node:assert/strict";
import { test } from "node:test";
import { rowsLabel } from "../src/utils/rowsLabel.js";

test("odmiana słowa „wiersz”", () => {
  const words = (n) => rowsLabel(n).split(" ").at(-1);
  assert.deepEqual(
    [0, 1, 2, 4, 5, 12, 14, 22, 112].map(words),
    ["wierszy", "wiersz", "wiersze", "wiersze", "wierszy", "wierszy", "wierszy", "wiersze", "wierszy"],
  );
});
