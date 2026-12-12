import assert from "node:assert/strict";
import { test } from "node:test";

import {
    computeNextTileLayout,
    hasLayoutChanged,
    sanitizeLayoutItems,
} from "../src/components/dashboards/dashboardLayout.js";

test("układa dwa wykresy obok siebie w siatce 12-kolumnowej, a trzeci w kolejnym wierszu", () => {
    const first = computeNextTileLayout([], "t1", "chart");
    assert.deepEqual({ x: first.x, y: first.y, w: first.w, h: first.h }, { x: 0, y: 0, w: 6, h: 5 });

    const second = computeNextTileLayout([first], "t2", "chart");
    assert.deepEqual({ x: second.x, y: second.y, w: second.w, h: second.h }, { x: 6, y: 0, w: 6, h: 5 });

    const third = computeNextTileLayout([first, second], "t3", "chart");
    assert.deepEqual({ x: third.x, y: third.y, w: third.w, h: third.h }, { x: 0, y: 5, w: 6, h: 5 });
});

test("układa cztery karty KPI w jednym rzędzie po 3 kolumny", () => {
    const items = [];
    for (const id of ["k1", "k2", "k3", "k4"]) {
        items.push(computeNextTileLayout(items, id, "kpi"));
    }
    assert.deepEqual(
        items.map((i) => [i.x, i.y, i.w]),
        [
            [0, 0, 3],
            [3, 0, 3],
            [6, 0, 3],
            [9, 0, 3],
        ]
    );
});

test("wykrywa rzeczywistą zmianę pozycji kafelka i uzupełnia brakujące wpisy układu", () => {
    const base = [{ i: "t1", x: 0, y: 0, w: 6, h: 5 }];
    assert.equal(hasLayoutChanged(base, [{ i: "t1", x: 0, y: 0, w: 6, h: 5, moved: false }]), false);
    assert.equal(hasLayoutChanged(base, [{ i: "t1", x: 0, y: 0, w: 12, h: 5 }]), true);

    const sanitized = sanitizeLayoutItems([], [{ id: "t1", type: "kpi" }]);
    assert.equal(sanitized.length, 1);
    assert.equal(sanitized[0].w, 3);
});