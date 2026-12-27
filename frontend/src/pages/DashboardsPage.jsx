import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useContainerWidth } from "react-grid-layout";
import { ReactGridLayout } from "react-grid-layout/legacy";
import "react-grid-layout/css/styles.css";

import { useDashboardStore } from "../store/useDashboardStore";
import { useDatasetStore } from "../store/useDatasetStore";
import { DashboardTile } from "../components/dashboards/DashboardTile";
import { GRID_COLS } from "../components/dashboards/dashboardLayout";
import { DashboardFilterBar } from "../components/dashboards/DashboardFilterBar";
import {
  extractClickFilter,
  extractSelectionFilters,
} from "../components/dashboards/crossFilterUtils";

export default function DashboardsPage() {
  const navigate = useNavigate();
  const { width, containerRef, mounted } = useContainerWidth({
    measureBeforeMount: true,
  });

  const fileId = useDatasetStore((s) => s.fileId);
  const {
    dashboards,
    activeDashboardId,
    activeDashboard,
    isDirty,
    isLoading,
    isSaving,
    error,
    fetchDashboards,
    selectDashboard,
    createDashboard,
    renameActiveDashboard,
    updateLocalLayout,
    saveActiveDashboard,
    removeTileFromActive,
    deleteActiveDashboard,
    addManualGlobalFilter,
    toggleCrossFilter,
    setTileSelectionFilters,
    removeGlobalFilter,
    clearGlobalFilters,
  } = useDashboardStore();

  const [isCreating, setIsCreating] = useState(false);
  const [newDashName, setNewDashName] = useState("");
  const [savedToast, setSavedToast] = useState(false);
  const [isConfirmingDelete, setIsConfirmingDelete] = useState(false);

  useEffect(() => {
    fetchDashboards();
  }, [fetchDashboards]);

  const handleCreateSubmit = async (e) => {
    e.preventDefault();
    if (!newDashName.trim()) return;
    await createDashboard(newDashName, fileId);
    setNewDashName("");
    setIsCreating(false);
  };

  const handleSaveLayout = async () => {
    await saveActiveDashboard();
    setSavedToast(true);
    setTimeout(() => setSavedToast(false), 1800);
  };

  const handleConfirmDelete = async () => {
    await deleteActiveDashboard();
    setIsConfirmingDelete(false);
  };

  const handleTilePlotlyClick = (tile, eData) => {
    const clickFilter = extractClickFilter(tile, eData);
    if (clickFilter) {
      toggleCrossFilter(clickFilter);
    }
  };

  const handleTilePlotlySelected = (tile, eData) => {
    if (!eData || !eData.points || eData.points.length === 0) {
      setTileSelectionFilters(tile.id, []);
      return;
    }
    const selFilters = extractSelectionFilters(tile, eData);
    setTileSelectionFilters(tile.id, selFilters);
  };

  const tiles = activeDashboard?.tiles || [];
  const layout = activeDashboard?.layout || [];

  return (
    <div className="flex flex-col h-full w-full bg-page font-sans overflow-hidden">
      {/* Pasek kontrolny Dashboardu */}
      <div className="bg-white border-b border-slate-200 px-6 py-3.5 flex items-center justify-between gap-4 flex-wrap shrink-0 shadow-xs">
        <div className="flex items-center gap-3 flex-wrap">
          <span className="text-lg">🎛️</span>

          {dashboards.length > 0 ? (
            <>
              <select
                value={activeDashboardId || ""}
                onChange={(e) => selectDashboard(e.target.value)}
                className="bg-slate-100 border border-slate-200 text-slate-800 font-bold text-sm rounded-xl px-3 py-1.5 outline-none focus:border-brand-500 cursor-pointer"
              >
                {dashboards.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.tiles?.length || 0})
                  </option>
                ))}
              </select>

              {activeDashboard && (
                <input
                  type="text"
                  value={activeDashboard.name}
                  onChange={(e) => renameActiveDashboard(e.target.value)}
                  className="px-2.5 py-1 text-xs border border-transparent hover:border-slate-200 focus:border-brand-500 focus:bg-white bg-transparent rounded-lg text-slate-600 outline-none w-44"
                  title="Kliknij, aby zmienić nazwę dashboardu"
                />
              )}
            </>
          ) : (
            <h1 className="text-base font-bold text-slate-800">
              Interaktywne Dashboardy
            </h1>
          )}

          {isDirty && (
            <span className="text-[11px] bg-amber-50 text-amber-700 border border-amber-200 px-2.5 py-0.5 rounded-full font-semibold">
              ● Niezapisane zmiany układu
            </span>
          )}
          {savedToast && (
            <span className="text-[11px] bg-emerald-50 text-emerald-700 border border-emerald-200 px-2.5 py-0.5 rounded-full font-semibold">
              ✓ Zapisano w SQLite
            </span>
          )}
        </div>

        {/* Akcje dashboardu */}
        <div className="flex items-center gap-2">
          {isCreating ? (
            <form onSubmit={handleCreateSubmit} className="flex items-center gap-1.5">
              <input
                type="text"
                autoFocus
                value={newDashName}
                onChange={(e) => setNewDashName(e.target.value)}
                placeholder="Nazwa dashboardu..."
                className="px-2.5 py-1.5 text-xs border border-brand-300 rounded-lg outline-none bg-white w-44"
              />
              <button
                type="submit"
                disabled={isSaving}
                className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold rounded-lg text-xs cursor-pointer"
              >
                Utwórz
              </button>
              <button
                type="button"
                onClick={() => setIsCreating(false)}
                className="px-2 py-1.5 text-slate-500 hover:text-slate-700 text-xs cursor-pointer"
              >
                Anuluj
              </button>
            </form>
          ) : (
            <button
              type="button"
              onClick={() => setIsCreating(true)}
              className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold rounded-lg text-xs transition-colors cursor-pointer"
            >
              + Nowy dashboard
            </button>
          )}

          <button
            type="button"
            onClick={() => navigate("/charts/new")}
            className="px-3 py-1.5 bg-brand-50 hover:bg-brand-100 text-brand-700 border border-brand-200 font-semibold rounded-lg text-xs transition-colors cursor-pointer"
          >
            + Dodaj wykres / KPI
          </button>

          {activeDashboard && (
            <>
              <button
                type="button"
                onClick={handleSaveLayout}
                disabled={isSaving || !isDirty}
                className="px-3.5 py-1.5 bg-brand-accent hover:bg-brand-accent-hover disabled:opacity-50 text-on-brand font-semibold rounded-lg text-xs shadow-xs transition-colors cursor-pointer"
              >
                {isSaving ? "Zapisywanie..." : "💾 Zapisz układ"}
              </button>
              <button
                type="button"
                onClick={() => setIsConfirmingDelete(true)}
                disabled={isSaving}
                className="px-2.5 py-1.5 bg-rose-50 hover:bg-rose-100 text-rose-600 border border-rose-200 font-semibold rounded-lg text-xs transition-colors cursor-pointer"
                title="Usuń bieżący dashboard"
              >
                🗑
              </button>
            </>
          )}
        </div>
      </div>

      {activeDashboard && (
        <DashboardFilterBar
          dashboard={activeDashboard}
          onAddManualFilter={addManualGlobalFilter}
          onRemoveFilter={removeGlobalFilter}
          onClearAll={clearGlobalFilters}
        />
      )}

      {error && (
        <div className="mx-6 mt-3 p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 font-medium">
          {error}
        </div>
      )}

      {/* Główny obszar siatki kafelków */}
      <div ref={containerRef} className="flex-1 overflow-y-auto p-4">
        {isLoading ? (
          <div className="h-full flex items-center justify-center text-xs text-slate-500 font-semibold">
            Ładowanie dashboardów z bazy SQLite...
          </div>
        ) : !activeDashboard ? (
          <div className="h-full flex items-center justify-center">
            <div className="bg-white border-2 border-dashed border-slate-300 rounded-2xl p-8 max-w-md text-center space-y-3 shadow-2xs">
              <div className="text-3xl">🎛️</div>
              <h2 className="text-base font-bold text-slate-800">
                Brak zapisanych dashboardów
              </h2>
              <p className="text-xs text-slate-500 leading-relaxed">
                Utwórz pusty dashboard przyciskiem powyżej albo przejdź do{" "}
                <strong>Kreatora Wykresów</strong> lub{" "}
                <strong>Sandboxa Pythona</strong> i kliknij{" "}
                <strong>„📌 Przypnij”</strong>.
              </p>
              <div className="flex items-center justify-center gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => createDashboard("Dashboard Analityczny", fileId)}
                  className="px-4 py-2 bg-brand-accent hover:bg-brand-accent-hover text-on-brand text-xs font-semibold rounded-xl cursor-pointer"
                >
                  + Utwórz pierwszy dashboard
                </button>
                <button
                  type="button"
                  onClick={() => navigate("/charts/new")}
                  className="px-4 py-2 bg-brand hover:bg-brand-hover text-on-brand text-xs font-semibold rounded-xl cursor-pointer"
                >
                  Otwórz Kreator Wykresów →
                </button>
              </div>
            </div>
          </div>
        ) : tiles.length === 0 ? (
          <div className="h-full flex items-center justify-center">
            <div className="bg-white border-2 border-dashed border-slate-300 rounded-2xl p-8 max-w-md text-center space-y-3">
              <div className="text-3xl">📌</div>
              <h2 className="text-base font-bold text-slate-800">
                Dashboard „{activeDashboard.name}” jest pusty
              </h2>
              <p className="text-xs text-slate-500">
                Przypnij wykresy lub karty KPI z Kreatora Wykresów albo z
                Notatnika Sandboxa, aby ułożyć je na siatce.
              </p>
              <div className="flex items-center justify-center gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => navigate("/charts/new")}
                  className="px-4 py-2 bg-brand hover:bg-brand-hover text-on-brand text-xs font-semibold rounded-xl cursor-pointer"
                >
                  + Dodaj z Kreatora Wykresów
                </button>
                <button
                  type="button"
                  onClick={() => navigate("/script-editor")}
                  className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold rounded-xl cursor-pointer"
                >
                  🐍 Dodaj z Sandboxa
                </button>
              </div>
            </div>
          </div>
        ) : (
          mounted && (
            <ReactGridLayout
              width={width}
              cols={GRID_COLS}
              rowHeight={68}
              margin={[16, 16]}
              layout={layout}
              onLayoutChange={updateLocalLayout}
              draggableHandle=".tile-drag-handle"
              draggableCancel=".tile-no-drag"
              isResizable
              isDraggable
            >
              {tiles.map((tile) => (
                <div key={tile.id}>
                  <DashboardTile
                    tile={tile}
                    globalFilters={activeDashboard.global_filters || []}
                    onRemove={removeTileFromActive}
                    onPlotlyClick={handleTilePlotlyClick}
                    onPlotlySelected={handleTilePlotlySelected}
                  />
                </div>
              ))}
            </ReactGridLayout>
          )
        )}
      </div>
      {isConfirmingDelete && activeDashboard && (
        <div
          onClick={() => !isSaving && setIsConfirmingDelete(false)}
          className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-white text-slate-800 rounded-2xl border border-slate-200 shadow-2xl w-full max-w-sm overflow-hidden"
          >
            <div className="px-5 py-4 bg-rose-50/70 border-b border-rose-100 flex items-center gap-2.5">
              <span className="text-base">⚠️</span>
              <h3 className="text-sm font-bold text-rose-900">
                Usunąć dashboard?
              </h3>
            </div>

            <div className="p-5 text-xs text-slate-600 space-y-2 leading-relaxed">
              <p>
                Czy na pewno chcesz bezpowrotnie usunąć dashboard{" "}
                <strong className="text-slate-900">
                  „{activeDashboard.name}”
                </strong>
                ?
              </p>
              <p className="text-[11px] text-slate-400">
                Wraz z nim zostanie usunięty układ siatki oraz przypięte kafelki (
                {tiles.length}). Tej operacji nie można cofnąć.
              </p>
            </div>

            <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2 text-xs">
              <button
                type="button"
                disabled={isSaving}
                onClick={() => setIsConfirmingDelete(false)}
                className="px-3.5 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 font-semibold cursor-pointer"
              >
                Anuluj
              </button>
              <button
                type="button"
                disabled={isSaving}
                onClick={handleConfirmDelete}
                className="px-4 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 disabled:opacity-50 text-white font-semibold shadow-xs cursor-pointer"
              >
                {isSaving ? "Usuwanie..." : "Usuń dashboard"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}