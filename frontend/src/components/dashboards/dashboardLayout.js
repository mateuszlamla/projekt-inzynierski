export const GRID_COLS = 12;

export const DEFAULT_TILE_SIZES = {
    chart: { w: 6, h: 5, minW: 3, minH: 3 },
    sandbox_chart: { w: 6, h: 5, minW: 3, minH: 3 },
    kpi: { w: 3, h: 2, minW: 2, minH: 2 },
};

/**
 * Oblicza następną wolną pozycję (x, y, w, h) w siatce 12-kolumnowej dla nowego kafelka.
 */
export function computeNextTileLayout(
    existingLayout = [],
    tileId,
    tileType = "chart"
) {
    const preset = DEFAULT_TILE_SIZES[tileType] || DEFAULT_TILE_SIZES.chart;
    const { w, h, minW, minH } = preset;

    if (!Array.isArray(existingLayout) || existingLayout.length === 0) {
        return { i: tileId, x: 0, y: 0, w, h, minW, minH };
    }

    const collides = (candX, candY) =>
        existingLayout.some((item) => {
            const ix = Number(item.x) || 0;
            const iy = Number(item.y) || 0;
            const iw = Number(item.w) || 6;
            const ih = Number(item.h) || 4;
            return (
                candX < ix + iw &&
                candX + w > ix &&
                candY < iy + ih &&
                candY + h > iy
            );
        });

    const maxY = existingLayout.reduce(
        (acc, item) => Math.max(acc, (Number(item.y) || 0) + (Number(item.h) || 4)),
        0
    );

    for (let y = 0; y <= maxY; y += 1) {
        for (let x = 0; x <= GRID_COLS - w; x += w) {
            if (!collides(x, y)) {
                return { i: tileId, x, y, w, h, minW, minH };
            }
        }
    }

    return { i: tileId, x: 0, y: maxY, w, h, minW, minH };
}

/**
 * Porównuje dwa układy siatki, ignorując wewnętrzne flagi dodawane przez react-grid-layout.
 */
export function hasLayoutChanged(prevLayout = [], nextLayout = []) {
    if (prevLayout.length !== nextLayout.length) return true;
    const prevMap = new Map(prevLayout.map((item) => [item.i, item]));

    for (const next of nextLayout) {
        const prev = prevMap.get(next.i);
        if (!prev) return true;
        if (
            prev.x !== next.x ||
            prev.y !== next.y ||
            prev.w !== next.w ||
            prev.h !== next.h
        ) {
            return true;
        }
    }
    return false;
}

export function sanitizeLayoutItems(rawLayout = [], tiles = []) {
    const tileMap = new Map(tiles.map((t) => [t.id, t]));
    const existingMap = new Map(rawLayout.map((item) => [item.i, item]));

    const clean = [];
    for (const tile of tiles) {
        const found = existingMap.get(tile.id);
        const preset = DEFAULT_TILE_SIZES[tile.type] || DEFAULT_TILE_SIZES.chart;
        if (found) {
            clean.push({
                i: tile.id,
                x: Number(found.x) || 0,
                y: Number(found.y) || 0,
                w: Number(found.w) || preset.w,
                h: Number(found.h) || preset.h,
                minW: found.minW ?? preset.minW,
                minH: found.minH ?? preset.minH,
            });
        } else if (tileMap.has(tile.id)) {
            clean.push(computeNextTileLayout(clean, tile.id, tile.type));
        }
    }
    return clean;
}