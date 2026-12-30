import {
  BarChartSettings,
  BoxChartSettings,
  HeatmapChartSettings,
  LineChartSettings,
  PieChartSettings,
  ScatterChartSettings,
} from "./nodes/ChartNodeSettings";
import { ChiSquareSettings } from "./nodes/ChiSquareSettings";
import { CorrelationSettings } from "./nodes/CorrelationSettings";
import { CsvUploadSettings } from "./nodes/CsvUploadSettings";
import { DataViewSettings } from "./nodes/DataViewSettings";
import { DescriptiveStatsSettings } from "./nodes/DescriptiveStatsSettings";
import { KMeansSettings } from "./nodes/KMeansSettings";
import { PCASettings } from "./nodes/PCASettings";
import { LinearRegressionSettings } from "./nodes/LinearRegressionSettings";
import { OutliersSettings } from "./nodes/OutliersSettings";
import { ReportSettings } from "./nodes/ReportSettings";
import { TransformSettings } from "./nodes/TransformSettings";
import { TTestSettings } from "./nodes/TTestSettings";

/**
 * Rejestr węzłów potoku. Dodanie nowego węzła: wpis w NODE_CATEGORIES (paleta)
 * i, jeśli węzeł ma okno konfiguracji, wpis w NODE_SETTINGS.
 */

export const NODE_WIDTH = 220;

// Paleta węzłów: kategorie z kolorami i typy węzłów z liczbą portów
export const NODE_CATEGORIES = [
  {
    category: "Źródła danych",
    color: "bg-emerald-500 border-emerald-600",
    headerColor: "bg-emerald-100 text-emerald-800",
    items: [
      {
        type: "csv",
        label: "Import CSV",
        icon: "FileText",
        inputs: 0,
        outputs: 1,
      },
    ],
  },
  {
    category: "Transformacja",
    color: "bg-blue-500 border-blue-600",
    headerColor: "bg-blue-100 text-blue-800",
    items: [
      {
        type: "filter",
        label: "Filtruj",
        icon: "Filter",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "drop_duplicates",
        label: "Usuń duplikaty",
        icon: "Filter",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "fill_null",
        label: "Uzupełnij braki",
        icon: "Filter",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "cast",
        label: "Zmień typ",
        icon: "Filter",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "combine",
        label: "Łącz",
        icon: "Combine",
        inputs: 2,
        outputs: 1,
      },
    ],
  },
  {
    category: "Wizualizacja",
    color: "bg-purple-500 border-purple-600",
    headerColor: "bg-purple-100 text-purple-800",
    // Wykresy mają wyjście, żeby można je było podłączyć do raportu PDF
    items: [
      {
        type: "bar_chart",
        label: "Wykres słupkowy",
        icon: "BarChart",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "line_chart",
        label: "Wykres liniowy",
        icon: "LineChart",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "scatter_chart",
        label: "Wykres punktowy",
        icon: "ScatterChart",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "pie_chart",
        label: "Wykres kołowy",
        icon: "PieChart",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "heatmap_chart",
        label: "Mapa ciepła",
        icon: "HeatmapChart",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "box_chart",
        label: "Wykres pudełkowy",
        icon: "BoxChart",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "table_view",
        label: "Podgląd danych",
        icon: "FileText",
        inputs: 1,
        outputs: 0,
      },
    ],
  },
  {
    category: "Analiza",
    color: "bg-teal-500 border-teal-600",
    headerColor: "bg-teal-100 text-teal-800",
    items: [
      {
        type: "descriptive_stats",
        label: "Statystyki opisowe",
        icon: "Sigma",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "correlation",
        label: "Korelacje",
        icon: "Grid",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "t_test",
        label: "Test t-Studenta",
        icon: "Compare",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "chi_square",
        label: "Test chi-kwadrat",
        icon: "Grid",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "outliers",
        label: "Wartości odstające",
        icon: "Outlier",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "kmeans",
        label: "K-średnie (klastry)",
        icon: "Clusters",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "pca",
        label: "PCA (składowe)",
        icon: "Components",
        inputs: 1,
        outputs: 1,
      },
      {
        type: "linear_regression",
        label: "Regresja liniowa",
        icon: "LineChart",
        inputs: 1,
        outputs: 1,
      },
    ],
  },
  {
    category: "Raportowanie",
    color: "bg-rose-500 border-rose-600",
    headerColor: "bg-rose-100 text-rose-800",
    items: [
      {
        // Jedno wejście przyjmuje wiele połączeń: każdy podłączony węzeł to sekcja raportu
        type: "report",
        label: "Raport PDF",
        icon: "Report",
        inputs: 1,
        outputs: 0,
      },
    ],
  },
];

// Okno konfiguracji węzła: komponent ustawień i szerokość okna (wide dla wykresów i analiz)
export const NODE_SETTINGS = {
  csv: { component: CsvUploadSettings },
  filter: { component: TransformSettings },
  drop_duplicates: { component: TransformSettings },
  fill_null: { component: TransformSettings },
  cast: { component: TransformSettings },
  combine: { component: TransformSettings },
  bar_chart: { component: BarChartSettings, wide: true },
  line_chart: { component: LineChartSettings, wide: true },
  scatter_chart: { component: ScatterChartSettings, wide: true },
  pie_chart: { component: PieChartSettings, wide: true },
  heatmap_chart: { component: HeatmapChartSettings, wide: true },
  box_chart: { component: BoxChartSettings, wide: true },
  table_view: { component: DataViewSettings, wide: true },
  descriptive_stats: { component: DescriptiveStatsSettings, wide: true },
  correlation: { component: CorrelationSettings, wide: true },
  t_test: { component: TTestSettings, wide: true },
  chi_square: { component: ChiSquareSettings, wide: true },
  outliers: { component: OutliersSettings, wide: true },
  kmeans: { component: KMeansSettings, wide: true },
  pca: { component: PCASettings, wide: true },
  linear_regression: { component: LinearRegressionSettings, wide: true },
  report: { component: ReportSettings, wide: true },
};
