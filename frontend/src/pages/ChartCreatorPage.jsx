import { useState, useMemo, useEffect } from "react";
import { useDatasetStore } from "../store/useDatasetStore";
import { useChartStore } from "../store/useChartStore";
import { SAMPLE_DATASET } from "../components/charts/chartConstants";
import {
  computeAggregatedData,
  computeDemoSeries,
  computeDemoHeatmap,
  buildPlotlyData,
  buildPlotlyLayout,
} from "../components/charts/chartBuilders";
import { ChartSidebar } from "../components/charts/ChartSidebar";
import { ChartToolbar } from "../components/charts/ChartToolbar";
import { ChartDropZones } from "../components/charts/ChartDropZones";
import { ChartRecommendations } from "../components/charts/ChartRecommendations";
import { ChartPreview } from "../components/charts/ChartPreview";
import { ChartStylePanel } from "../components/charts/ChartStylePanel";

function getColumnMeta(dtype = "") {
  const lower = dtype.toLowerCase();
  if (lower.includes("int") || lower.includes("float") || lower.includes("decimal")) {
    return { type: "number", icon: "#" };
  }
  if (lower.includes("date") || lower.includes("time")) {
    return { type: "date", icon: "📅" };
  }
  if (lower.includes("bool")) {
    return { type: "boolean", icon: "?" };
  }
  return { type: "category", icon: "Abc" };
}

export default function ChartCreatorPage() {
  const {
    fileId,
    columns,
    columnTypes,
    uploadFile,
    fetchDatasets,
  } = useDatasetStore();

  const {
    chartType,
    xAxis,
    yAxis,
    color,
    size,
    aggregation,
    colorHex,
    theme,
    palette,
    title,
    xLabel,
    yLabel,
    showGrid,
    showValues,
    rotation,
    orientation,
    sortOrder,
    limit,
    filters,
    downsample,
    downsampleThreshold,
    layoutOverrides,
    rawData,
    isLoading,
    isSuggesting,
    fetchChartData,
    fetchSuggestions,
    generateChart,
  } = useChartStore();

  const [activeTab, setActiveTab] = useState("visual");
  const [renderEngine, setRenderEngine] = useState("plotly");
  const [uploadLoading, setUploadLoading] = useState(false);
  const [interactionEvent, setInteractionEvent] = useState(null);
  const [isStylePanelOpen, setIsStylePanelOpen] = useState(true);

  // Sync available datasets on mount (e.g. uploaded earlier in PipelinePage)
  useEffect(() => {
    fetchDatasets();
  }, [fetchDatasets]);

  const activeColumns = useMemo(() => {
    if (columns && columns.length > 0) {
      return columns.map((c) => {
        const dtype = columnTypes?.[c] || "";
        const meta = getColumnMeta(dtype);
        return { name: c, dtype, ...meta };
      });
    }
    return [
      { name: "region", dtype: "String", type: "category", icon: "Abc" },
      { name: "sprzedaz_pln", dtype: "Float64", type: "number", icon: "#" },
      { name: "kategoria", dtype: "String", type: "category", icon: "Abc" },
      { name: "data_zamowienia", dtype: "Date", type: "date", icon: "📅" },
      { name: "marza_procent", dtype: "Float64", type: "number", icon: "%" },
      { name: "ilosc_sztuk", dtype: "Int64", type: "number", icon: "#" },
    ];
  }, [columns, columnTypes]);

  // Ignore stale axis names that belong to a previously loaded CSV
  const validColNames = useMemo(
    () => new Set(activeColumns.map((c) => c.name)),
    [activeColumns]
  );
  const safeX = xAxis && validColNames.has(xAxis) ? xAxis : "";
  const safeY = yAxis && validColNames.has(yAxis) ? yAxis : "";

  const effX = safeX || activeColumns[0]?.name || "region";
  const effY =
    safeY ||
    (activeColumns[1]?.name !== effX
      ? activeColumns[1]?.name
      : activeColumns[0]?.name) ||
    "sprzedaz_pln";
  const effColor = color && validColNames.has(color) ? color : "";
  const effSize = size && validColNames.has(size) ? size : "";

  // Fetch full Polars-aggregated / downsampled data from backend whenever config changes
  useEffect(() => {
    if (!fileId || !effX || !effY) return;
    const timer = setTimeout(() => {
      fetchChartData(fileId, effX, effY, effColor, effSize);
    }, 150);
    return () => clearTimeout(timer);
  }, [
    fileId,
    effX,
    effY,
    effColor,
    effSize,
    aggregation,
    chartType,
    sortOrder,
    limit,
    filters,
    downsample,
    downsampleThreshold,
    fetchChartData,
  ]);

  // Automatyczny re-render statycznego PNG (Matplotlib), gdy aktywny jest tryb static
  useEffect(() => {
    if (renderEngine !== "static" || !fileId || !effX || !effY) return;
    const timer = setTimeout(() => {
      generateChart(fileId, effX, effY, effColor, effSize);
    }, 200);
    return () => clearTimeout(timer);
  }, [
    renderEngine,
    fileId,
    effX,
    effY,
    effColor,
    effSize,
    aggregation,
    chartType,
    sortOrder,
    limit,
    orientation,
    colorHex,
    palette,
    theme,
    title,
    xLabel,
    yLabel,
    rotation,
    showGrid,
    showValues,
    filters,
    downsample,
    downsampleThreshold,
    generateChart,
  ]);

  const aggregatedData = useMemo(() => {
    if (fileId) {
      return {
        labels: rawData?.x || [],
        values: rawData?.y || [],
        sizes: rawData?.sizes || null,
      };
    }
    return computeAggregatedData(
      SAMPLE_DATASET,
      effX,
      effY,
      aggregation,
      sortOrder,
      limit,
      effSize
    );
  }, [fileId, rawData, effX, effY, effSize, aggregation, sortOrder, limit]);

  const activeSeries = useMemo(() => {
    if (fileId) {
      return rawData?.series || null;
    }
    return computeDemoSeries(
      SAMPLE_DATASET,
      effX,
      effY,
      effColor,
      effSize,
      aggregation,
      chartType,
      sortOrder,
      limit
    );
  }, [
    fileId,
    rawData,
    effX,
    effY,
    effColor,
    effSize,
    aggregation,
    chartType,
    sortOrder,
    limit,
  ]);

  const plotlyPlotData = useMemo(() => {
    return buildPlotlyData({
      aggregatedData,
      chartType,
      effX,
      effY,
      effColor,
      effSize,
      aggregation,
      datasetToUse: SAMPLE_DATASET,
      isBackendData: Boolean(fileId),
      series: activeSeries,
      heatmapData:
        chartType === "heatmap"
          ? fileId
            ? rawData?.heatmap
            : computeDemoHeatmap(
              SAMPLE_DATASET,
              effX,
              effY,
              effColor,
              aggregation
            )
          : null,
      sizes: aggregatedData.sizes,
      counts: fileId ? rawData?.counts : null,
      meta: fileId ? rawData?.meta : null,
      colorHex,
      palette,
      theme,
      showValues,
      orientation,
    });
  }, [
    aggregatedData,
    activeSeries,
    chartType,
    effX,
    effY,
    effColor,
    effSize,
    aggregation,
    fileId,
    rawData,
    colorHex,
    palette,
    theme,
    showValues,
    orientation,
  ]);

  const plotlyLayout = useMemo(() => {
    return buildPlotlyLayout({
      effX,
      effY,
      effColor,
      effSize,
      aggregation,
      chartType,
      title,
      xLabel,
      yLabel,
      showGrid,
      showValues,
      rotation,
      colorHex,
      theme,
      palette,
      orientation,
      sortOrder,
      limit,
      layoutOverrides,
    });
  }, [
    effX,
    effY,
    effColor,
    effSize,
    aggregation,
    chartType,
    title,
    xLabel,
    yLabel,
    showGrid,
    showValues,
    rotation,
    colorHex,
    theme,
    palette,
    orientation,
    sortOrder,
    limit,
    layoutOverrides,
  ]);

  const handleQuickUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadLoading(true);
    try {
      await uploadFile(file);
    } catch (err) {
      console.error(err);
    } finally {
      setUploadLoading(false);
      e.target.value = "";
    }
  };

  const handleGenerate = () => {
    if (!fileId) {
      alert("Najpierw wgraj plik CSV!");
      return;
    }
    if (renderEngine !== "static") {
      setRenderEngine("static");
    } else {
      generateChart(fileId, effX, effY, effColor, effSize);
    }
  };

  const handleGetSuggestions = () => {
    if (!fileId) {
      alert(
        "Najpierw wgraj plik CSV, aby silnik mógł przeanalizować typy i unikalność danych!"
      );
      return;
    }
    const colsToAnalyze = [effX, effY].filter(Boolean);
    fetchSuggestions(fileId, colsToAnalyze);
  };

  const handlePlotlyClick = (eData) => {
    const pt = eData.points?.[0];
    if (pt) {
      setInteractionEvent(
        `Kliknięto element: ${pt.x || pt.label || "Punkt"} = ${pt.y ?? pt.value} (index: ${pt.pointIndex})`
      );
    }
  };

  const handlePlotlySelected = (eData) => {
    const pts = eData?.points || [];
    if (pts.length > 0) {
      setInteractionEvent(
        `Zaznaczono lasso/boxem: ${pts.length} punktów (Cross-filtering aktywny)`
      );
    } else {
      setInteractionEvent(null);
    }
  };

  return (
    <div className="flex h-full w-full bg-slate-100 font-sans overflow-hidden">
      <ChartSidebar
        activeColumns={activeColumns}
        effX={effX}
        effY={effY}
        effColor={effColor}
        effSize={effSize}
        uploadLoading={uploadLoading}
        onQuickUpload={handleQuickUpload}
      />

      <div className="flex-1 flex flex-col h-full overflow-hidden bg-slate-50">
        <ChartToolbar
          renderEngine={renderEngine}
          setRenderEngine={setRenderEngine}
          activeTab={activeTab}
          setActiveTab={setActiveTab}
          isStylePanelOpen={isStylePanelOpen}
          setIsStylePanelOpen={setIsStylePanelOpen}
          effX={effX}
          effY={effY}
          effColor={effColor}
          effSize={effSize}
        />

        <ChartDropZones
          effX={effX}
          effY={effY}
          effColor={effColor}
          effSize={effSize}
          fileId={fileId}
          isLoading={isLoading}
          isSuggesting={isSuggesting}
          onGenerate={handleGenerate}
          onGetSuggestions={handleGetSuggestions}
        />

        <ChartRecommendations effX={effX} effY={effY} />

        <ChartPreview
          activeTab={activeTab}
          renderEngine={renderEngine}
          effX={effX}
          effY={effY}
          effColor={effColor}
          effSize={effSize}
          activeColumns={activeColumns}
          fileId={fileId}
          plotlyPlotData={plotlyPlotData}
          plotlyLayout={plotlyLayout}
          interactionEvent={interactionEvent}
          onClearInteraction={() => setInteractionEvent(null)}
          onPlotlyClick={handlePlotlyClick}
          onPlotlySelected={handlePlotlySelected}
        />
      </div>

      {isStylePanelOpen && (
        <ChartStylePanel onClose={() => setIsStylePanelOpen(false)} />
      )}
    </div>
  );
}