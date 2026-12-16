import { create } from "zustand";
import { dashboardApi } from "../api/dashboards";
import {
    computeNextTileLayout,
    hasLayoutChanged,
    sanitizeLayoutItems,
} from "../components/dashboards/dashboardLayout";
import {
    toggleTileCrossFilter,
    replaceTileSelectionFilters,
} from "../components/dashboards/crossFilterUtils";

export const useDashboardStore = create((set, get) => ({
    dashboards: [],
    activeDashboardId: null,
    activeDashboard: null,
    isDirty: false,
    isLoading: false,
    isSaving: false,
    error: null,

    fetchDashboards: async (preferredId = null) => {
        set({ isLoading: true, error: null });
        try {
            const res = await dashboardApi.listDashboards();
            const list = res.dashboards || [];
            const currentId = preferredId || get().activeDashboardId;
            const selected =
                list.find((d) => d.id === currentId) || list[0] || null;

            set({
                dashboards: list,
                activeDashboardId: selected?.id || null,
                activeDashboard: selected
                    ? {
                        ...selected,
                        layout: sanitizeLayoutItems(selected.layout, selected.tiles),
                    }
                    : null,
                isDirty: false,
                isLoading: false,
            });
            return list;
        } catch (err) {
            set({
                error: err.response?.data?.detail || err.message || "Błąd ładowania dashboardów",
                isLoading: false,
            });
            return [];
        }
    },

    selectDashboard: (dashboardId) => {
        const found = get().dashboards.find((d) => d.id === dashboardId) || null;
        set({
            activeDashboardId: found?.id || null,
            activeDashboard: found
                ? {
                    ...found,
                    layout: sanitizeLayoutItems(found.layout, found.tiles),
                }
                : null,
            isDirty: false,
            error: null,
        });
    },

    createDashboard: async (name, fileId = null) => {
        set({ isSaving: true, error: null });
        try {
            const res = await dashboardApi.saveDashboard({
                name: name.trim() || "Nowy Dashboard",
                file_id: fileId,
                layout: [],
                tiles: [],
                global_filters: [],
            });
            const created = res.dashboard;
            set((state) => ({
                dashboards: [created, ...state.dashboards],
                activeDashboardId: created.id,
                activeDashboard: created,
                isDirty: false,
                isSaving: false,
            }));
            return created;
        } catch (err) {
            set({
                error: err.response?.data?.detail || err.message || "Nie udało się utworzyć dashboardu",
                isSaving: false,
            });
            throw err;
        }
    },

    updateLocalLayout: (nextRglLayout) => {
        const active = get().activeDashboard;
        if (!active) return;

        const normalized = sanitizeLayoutItems(nextRglLayout, active.tiles);
        if (!hasLayoutChanged(active.layout, normalized)) return;

        set({
            activeDashboard: { ...active, layout: normalized },
            isDirty: true,
        });
    },

    renameActiveDashboard: (newName) => {
        const active = get().activeDashboard;
        if (!active) return;
        set({
            activeDashboard: { ...active, name: newName },
            isDirty: true,
        });
    },

    saveActiveDashboard: async () => {
        const active = get().activeDashboard;
        if (!active) return null;

        set({ isSaving: true, error: null });
        try {
            const res = await dashboardApi.updateDashboard(active.id, {
                name: active.name.trim() || "Dashboard",
                description: active.description || "",
                file_id: active.file_id || null,
                layout: sanitizeLayoutItems(active.layout, active.tiles),
                tiles: active.tiles,
                global_filters: active.global_filters || [],
            });
            const saved = res.dashboard;
            set((state) => ({
                dashboards: state.dashboards.map((d) => (d.id === saved.id ? saved : d)),
                activeDashboard: saved,
                isDirty: false,
                isSaving: false,
            }));
            return saved;
        } catch (err) {
            set({
                error: err.response?.data?.detail || err.message || "Błąd zapisu układu",
                isSaving: false,
            });
            throw err;
        }
    },

    removeTileFromActive: async (tileId) => {
        const active = get().activeDashboard;
        if (!active) return;

        const nextTiles = active.tiles.filter((t) => t.id !== tileId);
        const nextLayout = active.layout.filter((l) => l.i !== tileId);

        set({ isSaving: true, error: null });
        try {
            const res = await dashboardApi.updateDashboard(active.id, {
                tiles: nextTiles,
                layout: nextLayout,
            });
            const saved = res.dashboard;
            set((state) => ({
                dashboards: state.dashboards.map((d) => (d.id === saved.id ? saved : d)),
                activeDashboard: saved,
                isDirty: false,
                isSaving: false,
            }));
        } catch (err) {
            set({
                error: err.response?.data?.detail || err.message || "Błąd usuwania kafelka",
                isSaving: false,
            });
        }
    },

    deleteActiveDashboard: async () => {
        const active = get().activeDashboard;
        if (!active) return;

        set({ isSaving: true, error: null });
        try {
            await dashboardApi.deleteDashboard(active.id);
            const remaining = get().dashboards.filter((d) => d.id !== active.id);
            const next = remaining[0] || null;
            set({
                dashboards: remaining,
                activeDashboardId: next?.id || null,
                activeDashboard: next,
                isDirty: false,
                isSaving: false,
            });
        } catch (err) {
            set({
                error: err.response?.data?.detail || err.message || "Błąd usuwania dashboardu",
                isSaving: false,
            });
        }
    },

    pinTileToDashboard: async ({
        targetDashboardId,
        newDashboardName,
        tile,
    }) => {
        set({ isSaving: true, error: null });
        try {
            const tileId = tile.id || `tile_${Date.now().toString(36)}`;
            const fullTile = { ...tile, id: tileId };

            if (!targetDashboardId || targetDashboardId === "__new__") {
                const firstLayout = computeNextTileLayout([], tileId, fullTile.type);
                const res = await dashboardApi.saveDashboard({
                    name: (newDashboardName || "Dashboard Analityczny").trim(),
                    file_id: fullTile.file_id || null,
                    layout: [firstLayout],
                    tiles: [fullTile],
                    global_filters: [],
                });
                const created = res.dashboard;
                set((state) => ({
                    dashboards: [created, ...state.dashboards],
                    activeDashboardId: created.id,
                    activeDashboard: created,
                    isDirty: false,
                    isSaving: false,
                }));
                return created;
            }

            const detailRes = await dashboardApi.getDashboard(targetDashboardId);
            const target = detailRes.dashboard;
            const cleanExistingLayout = sanitizeLayoutItems(
                target.layout,
                target.tiles
            );
            const nextSlot = computeNextTileLayout(
                cleanExistingLayout,
                tileId,
                fullTile.type
            );

            const updatedRes = await dashboardApi.updateDashboard(target.id, {
                file_id: target.file_id || fullTile.file_id || null,
                tiles: [...target.tiles, fullTile],
                layout: [...cleanExistingLayout, nextSlot],
            });
            const saved = updatedRes.dashboard;

            set((state) => {
                const exists = state.dashboards.some((d) => d.id === saved.id);
                const nextList = exists
                    ? state.dashboards.map((d) => (d.id === saved.id ? saved : d))
                    : [saved, ...state.dashboards];
                return {
                    dashboards: nextList,
                    activeDashboardId: saved.id,
                    activeDashboard: saved,
                    isDirty: false,
                    isSaving: false,
                };
            });
            return saved;
        } catch (err) {
            set({
                error: err.response?.data?.detail || err.message || "Nie udało się przypiąć kafelka",
                isSaving: false,
            });
            throw err;
        }
    },
    addManualGlobalFilter: ({ column, operator, value, fileId = null }) => {
        const active = get().activeDashboard;
        if (!active || !column) return;

        const newFilter = {
            id: `gf_${Date.now().toString(36)}`,
            column,
            operator: operator || "eq",
            value,
            sourceTileId: null,
            sourceTitle: null,
            fileId: fileId || active.file_id || null,
        };

        set({
            activeDashboard: {
                ...active,
                global_filters: [...(active.global_filters || []), newFilter],
            },
            isDirty: true,
        });
    },

    toggleCrossFilter: (crossFilter) => {
        const active = get().activeDashboard;
        if (!active || !crossFilter) return;

        const nextFilters = toggleTileCrossFilter(
            active.global_filters || [],
            crossFilter
        );
        set({
            activeDashboard: {
                ...active,
                global_filters: nextFilters,
            },
        });
    },

    setTileSelectionFilters: (sourceTileId, selectionFilters) => {
        const active = get().activeDashboard;
        if (!active) return;

        const nextFilters = replaceTileSelectionFilters(
            active.global_filters || [],
            sourceTileId,
            selectionFilters
        );
        set({
            activeDashboard: {
                ...active,
                global_filters: nextFilters,
            },
        });
    },

    removeGlobalFilter: (filterId) => {
        const active = get().activeDashboard;
        if (!active) return;

        const remaining = (active.global_filters || []).filter(
            (f) => f.id !== filterId
        );
        set({
            activeDashboard: {
                ...active,
                global_filters: remaining,
            },
            isDirty: true,
        });
    },

    clearGlobalFilters: () => {
        const active = get().activeDashboard;
        if (!active) return;

        set({
            activeDashboard: {
                ...active,
                global_filters: [],
            },
            isDirty: true,
        });
    },
}));