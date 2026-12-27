import { useEffect } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { useDatasetStore } from "./store/useDatasetStore";
import { useBrandStore } from "./store/useBrandStore";
import { Navbar } from "./components/layout/Navbar";
import PipelinePage from "./pages/PipelinePage";
import ChartCreatorPage from "./pages/ChartCreatorPage";
import BrandPage from "./pages/BrandPage";
import DashboardsPage from "./pages/DashboardsPage";
import ScriptEditorPage from "./pages/ScriptEditorPage";

export default function App() {
  const loadBrand = useBrandStore((s) => s.load);

  useEffect(() => {
    loadBrand();
  }, [loadBrand]);

  const fetchDatasets = useDatasetStore((s) => s.fetchDatasets);

  // Zbiory zapisane na serwerze są widoczne od razu, także po jego restarcie
  useEffect(() => {
    fetchDatasets();
  }, [fetchDatasets]);

  return (
    <BrowserRouter>
      <div className="flex flex-col h-screen w-screen overflow-hidden bg-page font-sans">
        <Navbar />
        <main className="flex-1 overflow-hidden relative">
          <Routes>
            <Route path="/" element={<PipelinePage />} />
            <Route path="/charts/new" element={<ChartCreatorPage />} />
            <Route path="/dashboards" element={<DashboardsPage />} />
            <Route path="/script-editor" element={<ScriptEditorPage />} />
            <Route path="/brand" element={<BrandPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
