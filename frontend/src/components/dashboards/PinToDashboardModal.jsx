import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useDashboardStore } from "../../store/useDashboardStore";

export function PinToDashboardModal({
    isOpen,
    onClose,
    defaultTitle = "Wykres",
    fileId = null,
    chartSpec = null,
    sandboxChart = null,
}) {
    const navigate = useNavigate();
    const { dashboards, activeDashboardId, fetchDashboards, pinTileToDashboard, isSaving } =
        useDashboardStore();

    const isSandboxMode = Boolean(sandboxChart);
    const [tileMode, setTileMode] = useState("chart"); // "chart" | "kpi"
    const [title, setTitle] = useState(defaultTitle);
    const [selectedDashId, setSelectedDashId] = useState("__new__");
    const [newDashName, setNewDashName] = useState("Dashboard Analityczny");
    const [goAfterPin, setGoAfterPin] = useState(true);
    const [localError, setLocalError] = useState(null);

    useEffect(() => {
        if (!isOpen) return;
        fetchDashboards().then((list) => {
            if (list.length > 0) {
                setSelectedDashId(activeDashboardId || list[0].id);
            } else {
                setSelectedDashId("__new__");
            }
        });
    }, [isOpen, activeDashboardId, fetchDashboards]);

    if (!isOpen) return null;

    const handleConfirm = async (e) => {
        e.preventDefault();
        setLocalError(null);

        const tileType = isSandboxMode
            ? "sandbox_chart"
            : tileMode === "kpi"
                ? "kpi"
                : "chart";

        const config = isSandboxMode
            ? {
                plotlyData: sandboxChart.data || [],
                plotlyLayout: sandboxChart.layout || {},
                varName: sandboxChart.name || "fig",
            }
            : chartSpec || {};

        try {
            await pinTileToDashboard({
                targetDashboardId: selectedDashId,
                newDashboardName: newDashName,
                tile: {
                    type: tileType,
                    title: title.trim() || defaultTitle,
                    file_id: fileId || null,
                    config,
                },
            });
            onClose();
            if (goAfterPin) {
                navigate("/dashboards");
            }
        } catch (err) {
            setLocalError(
                err.response?.data?.detail || err.message || "Błąd zapisu kafelka"
            );
        }
    };

    return (
        <div className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4">
            <form
                onSubmit={handleConfirm}
                className="bg-white text-slate-800 rounded-2xl border border-slate-200 shadow-2xl w-full max-w-md overflow-hidden"
            >
                <div className="px-5 py-4 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                        <span className="text-base">📌</span>
                        <h3 className="text-sm font-bold text-slate-800">
                            Przypnij do Dashboardu
                        </h3>
                    </div>
                    <button
                        type="button"
                        onClick={onClose}
                        className="text-slate-400 hover:text-slate-600 text-xs font-bold p-1 cursor-pointer"
                    >
                        ✕
                    </button>
                </div>

                <div className="p-5 space-y-4 text-xs">
                    {!isSandboxMode && (
                        <div>
                            <label className="block text-[11px] font-bold uppercase tracking-wide text-slate-600 mb-1.5">
                                Rodzaj kafelka
                            </label>
                            <div className="grid grid-cols-2 gap-2">
                                <button
                                    type="button"
                                    onClick={() => setTileMode("chart")}
                                    className={`py-2 px-3 rounded-xl border font-semibold flex items-center justify-center gap-1.5 cursor-pointer transition-all ${tileMode === "chart"
                                            ? "bg-purple-600 text-white border-purple-600 shadow-xs"
                                            : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                                        }`}
                                >
                                    <span>📊</span> Wykres Plotly
                                </button>
                                <button
                                    type="button"
                                    onClick={() => setTileMode("kpi")}
                                    className={`py-2 px-3 rounded-xl border font-semibold flex items-center justify-center gap-1.5 cursor-pointer transition-all ${tileMode === "kpi"
                                            ? "bg-blue-600 text-white border-blue-600 shadow-xs"
                                            : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                                        }`}
                                >
                                    <span>🔢</span> Karta KPI
                                </button>
                            </div>
                        </div>
                    )}

                    <div>
                        <label className="block text-[11px] font-bold uppercase tracking-wide text-slate-600 mb-1">
                            Tytuł kafelka
                        </label>
                        <input
                            type="text"
                            value={title}
                            onChange={(e) => setTitle(e.target.value)}
                            placeholder={defaultTitle}
                            className="w-full px-3 py-2 border border-slate-200 rounded-xl bg-slate-50 focus:bg-white focus:border-purple-500 outline-none text-xs"
                        />
                    </div>

                    <div>
                        <label className="block text-[11px] font-bold uppercase tracking-wide text-slate-600 mb-1">
                            Docelowy dashboard
                        </label>
                        <select
                            value={selectedDashId}
                            onChange={(e) => setSelectedDashId(e.target.value)}
                            className="w-full px-3 py-2 border border-slate-200 rounded-xl bg-slate-50 focus:bg-white focus:border-purple-500 outline-none text-xs cursor-pointer"
                        >
                            {dashboards.map((d) => (
                                <option key={d.id} value={d.id}>
                                    🎛️ {d.name} ({d.tiles?.length || 0} kafelków)
                                </option>
                            ))}
                            <option value="__new__">➕ Utwórz nowy dashboard...</option>
                        </select>
                    </div>

                    {selectedDashId === "__new__" && (
                        <div>
                            <label className="block text-[11px] font-bold uppercase tracking-wide text-slate-600 mb-1">
                                Nazwa nowego dashboardu
                            </label>
                            <input
                                type="text"
                                required
                                value={newDashName}
                                onChange={(e) => setNewDashName(e.target.value)}
                                placeholder="np. Sprzedaż Q4 2026"
                                className="w-full px-3 py-2 border border-slate-200 rounded-xl bg-slate-50 focus:bg-white focus:border-purple-500 outline-none text-xs"
                            />
                        </div>
                    )}

                    <label className="flex items-center gap-2 pt-1 cursor-pointer select-none">
                        <input
                            type="checkbox"
                            checked={goAfterPin}
                            onChange={(e) => setGoAfterPin(e.target.checked)}
                            className="w-4 h-4 accent-purple-600 rounded cursor-pointer"
                        />
                        <span className="text-slate-600 font-medium">
                            Przejdź do widoku Dashboardu po przypięciu
                        </span>
                    </label>

                    {localError && (
                        <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 font-medium">
                            {localError}
                        </div>
                    )}
                </div>

                <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2 text-xs">
                    <button
                        type="button"
                        onClick={onClose}
                        className="px-3.5 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 font-semibold cursor-pointer"
                    >
                        Anuluj
                    </button>
                    <button
                        type="submit"
                        disabled={isSaving}
                        className="px-4 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-700 disabled:opacity-50 text-white font-semibold shadow-xs cursor-pointer"
                    >
                        {isSaving ? "Zapisywanie..." : "Przypnij kafelek"}
                    </button>
                </div>
            </form>
        </div>
    );
}