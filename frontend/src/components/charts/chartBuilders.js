import { MULTI_PALETTES } from "./chartConstants";

/**
 * Skaluje surowe wartości liczbowe kolumny rozmiaru do czytelnego przedziału pikseli [minPx, maxPx].
 */
export function normalizeMarkerSizes(sizes, minPx = 7, maxPx = 32) {
  if (!sizes || sizes.length === 0) return null;
  const nums = sizes.map((v) => (Number.isFinite(Number(v)) ? Number(v) : 0));
  const minVal = Math.min(...nums);
  const maxVal = Math.max(...nums);
  if (maxVal === minVal) {
    return nums.map(() => Math.round((minPx + maxPx) / 2));
  }
  return nums.map((v) =>
    Math.round(minPx + ((v - minVal) / (maxVal - minVal)) * (maxPx - minPx))
  );
}

/**
 * Grupowanie, agregacja, sortowanie i limitowanie wierszy dla trybu demo (bez backendu).
 */
export function computeAggregatedData(
  datasetToUse,
  effX,
  effY,
  aggregation,
  sortOrder,
  limit,
  effSize = ""
) {
  if (!datasetToUse || datasetToUse.length === 0) {
    return { labels: [], values: [], sizes: null };
  }

  const groups = {};
  const sizeGroups = {};

  datasetToUse.forEach((row) => {
    const rawX = row[effX];
    const key =
      rawX !== undefined && rawX !== null && rawX !== ""
        ? String(rawX)
        : "(brak)";
    const numY = Number(row[effY]);
    const val = isNaN(numY) ? 1 : numY;

    if (!groups[key]) {
      groups[key] = [];
      sizeGroups[key] = [];
    }
    groups[key].push(val);
    if (effSize) {
      const numS = Number(row[effSize]);
      sizeGroups[key].push(isNaN(numS) ? 0 : numS);
    }
  });

  const reduceItems = (items) => {
    if (!items || items.length === 0) return 0;
    if (aggregation === "count") return items.length;
    if (aggregation === "mean") {
      const sum = items.reduce((acc, v) => acc + v, 0);
      return Math.round((sum / items.length) * 100) / 100;
    }
    if (aggregation === "min") return Math.min(...items);
    if (aggregation === "max") return Math.max(...items);
    if (aggregation === "median") {
      const sorted = [...items].sort((a, b) => a - b);
      const mid = Math.floor(sorted.length / 2);
      return sorted.length % 2 !== 0
        ? sorted[mid]
        : Math.round(((sorted[mid - 1] + sorted[mid]) / 2) * 100) / 100;
    }
    return items.reduce((acc, v) => acc + v, 0);
  };

  const labels = Object.keys(groups);
  let entries = labels.map((l) => ({
    label: l,
    value: reduceItems(groups[l]),
    size: effSize ? reduceItems(sizeGroups[l]) : null,
  }));

  if (sortOrder === "desc") {
    entries.sort((a, b) => (Number(b.value) || 0) - (Number(a.value) || 0));
  } else if (sortOrder === "asc") {
    entries.sort((a, b) => (Number(a.value) || 0) - (Number(b.value) || 0));
  } else if (sortOrder === "alpha") {
    entries.sort((a, b) => String(a.label).localeCompare(String(b.label)));
  }

  if (limit && limit !== "all") {
    const n = parseInt(limit, 10);
    if (!isNaN(n) && n > 0) {
      entries = entries.slice(0, n);
    }
  }

  return {
    labels: entries.map((e) => e.label),
    values: entries.map((e) => e.value),
    sizes: effSize ? entries.map((e) => e.size) : null,
  };
}

/**
 * Buduje wieloseryjne dane w trybie demo (gdy wybrano Kolor / Grupę bez pliku CSV).
 */
export function computeDemoSeries(
  datasetToUse,
  effX,
  effY,
  effColor,
  effSize,
  aggregation,
  chartType,
  sortOrder,
  limit
) {
  if (!effColor || effColor === effX || !datasetToUse?.length) return null;

  const byGroup = {};
  datasetToUse.forEach((row) => {
    const g =
      row[effColor] !== undefined && row[effColor] !== null
        ? String(row[effColor])
        : "(brak)";
    if (!byGroup[g]) byGroup[g] = [];
    byGroup[g].push(row);
  });

  return Object.entries(byGroup).map(([name, rows]) => {
    if (chartType === "scatter") {
      return {
        name,
        x: rows.map((r) => Number(r[effX]) || 0),
        y: rows.map((r) => Number(r[effY]) || 0),
        sizes: effSize ? rows.map((r) => Number(r[effSize]) || 0) : null,
      };
    }
    const agg = computeAggregatedData(
      rows,
      effX,
      effY,
      aggregation,
      sortOrder,
      limit,
      effSize
    );
    return {
      name,
      x: agg.labels,
      y: agg.values,
      sizes: agg.sizes,
    };
  });
}

/**
 * Budowa serii danych (traces) dla biblioteki Plotly.js.
 */
export function buildPlotlyData({
  aggregatedData,
  chartType,
  effX,
  effY,
  effSize = "",
  aggregation,
  datasetToUse,
  isBackendData = false,
  series = null,
  sizes = null,
  counts = null,
  meta = null,
  colorHex,
  palette,
  theme,
  showValues,
  orientation,
}) {
  const { labels, values } = aggregatedData;
  const paletteColors = MULTI_PALETTES[palette] || MULTI_PALETTES.custom;
  const hasMultiSeries = Array.isArray(series) && series.length > 0;

  if (chartType === "bar") {
    const isHoriz = orientation === "horizontal";

    if (hasMultiSeries) {
      return series.map((s, idx) => {
        const col = paletteColors[idx % paletteColors.length];
        return {
          type: "bar",
          name: s.name,
          orientation: isHoriz ? "h" : "v",
          x: isHoriz ? s.y : s.x,
          y: isHoriz ? s.x : s.y,
          marker: { color: col },
          text: showValues
            ? s.y.map((v) => (typeof v === "number" ? v.toLocaleString() : v))
            : undefined,
          textposition: showValues ? "auto" : undefined,
          hovertemplate: isHoriz
            ? `<b>%{y}</b> (${s.name})<br>${aggregation.toUpperCase()} ${effY}: %{x:,.2f}<extra></extra>`
            : `<b>%{x}</b> (${s.name})<br>${aggregation.toUpperCase()} ${effY}: %{y:,.2f}<extra></extra>`,
        };
      });
    }

    return [
      {
        type: "bar",
        orientation: isHoriz ? "h" : "v",
        x: isHoriz ? values : labels,
        y: isHoriz ? labels : values,
        marker: {
          color: colorHex || "#a855f7",
          line: { color: colorHex ? `${colorHex}dd` : "#7e22ce", width: 1.5 },
        },
        text: showValues
          ? values.map((v) => (typeof v === "number" ? v.toLocaleString() : v))
          : undefined,
        textposition: showValues ? "auto" : undefined,
        hovertemplate: isHoriz
          ? `<b>%{y}</b><br>${aggregation.toUpperCase()} ${effY}: %{x:,.2f}<extra></extra>`
          : `<b>%{x}</b><br>${aggregation.toUpperCase()} ${effY}: %{y:,.2f}<extra></extra>`,
      },
    ];
  } else if (chartType === "line") {
    if (hasMultiSeries) {
      return series.map((s, idx) => {
        const col = paletteColors[idx % paletteColors.length];
        const scaledSizes = normalizeMarkerSizes(s.sizes, 6, 22);
        return {
          type: "scatter",
          mode: "lines+markers",
          name: s.name,
          x: s.x,
          y: s.y,
          line: { color: col, width: 2.5, shape: "spline" },
          marker: { color: col, size: scaledSizes || 7 },
          customdata: s.sizes || undefined,
          hovertemplate:
            effSize && s.sizes
              ? `<b>%{x}</b> (${s.name})<br>${effY}: %{y:,.2f}<br>${effSize}: %{customdata:,.2f}<extra></extra>`
              : `<b>%{x}</b> (${s.name})<br>${effY}: %{y:,.2f}<extra></extra>`,
        };
      });
    }

    const scaledLineSizes = normalizeMarkerSizes(sizes, 6, 22);
    return [
      {
        type: "scatter",
        mode: "lines+markers",
        x: labels,
        y: values,
        line: { color: colorHex || "#3b82f6", width: 3, shape: "spline" },
        marker: {
          color: colorHex || "#1d4ed8",
          size: scaledLineSizes || 8,
        },
        customdata: sizes || undefined,
        text: showValues
          ? values.map((v) => (typeof v === "number" ? v.toLocaleString() : v))
          : undefined,
        textposition: showValues ? "top center" : undefined,
        hovertemplate:
          effSize && sizes
            ? `<b>%{x}</b><br>${effY}: %{y:,.2f}<br>${effSize}: %{customdata:,.2f}<extra></extra>`
            : `<b>%{x}</b><br>${effY}: %{y:,.2f}<extra></extra>`,
      },
    ];
  } else if (chartType === "scatter") {
    if (hasMultiSeries) {
      return series.map((s, idx) => {
        const col = paletteColors[idx % paletteColors.length];
        const scaledSizes = normalizeMarkerSizes(s.sizes, 7, 30);
        return {
          type: "scattergl",
          mode: "markers",
          name: s.name,
          x: s.x,
          y: s.y,
          marker: {
            color: col,
            size: scaledSizes || 9,
            opacity: 0.82,
            line: { color: "#ffffff", width: 0.8 },
          },
          customdata: s.sizes || undefined,
          hovertemplate:
            effSize && s.sizes
              ? `<b>${s.name}</b><br>${effX}: %{x}<br>${effY}: %{y}<br>${effSize}: %{customdata:,.2f}<extra></extra>`
              : `<b>${s.name}</b><br>${effX}: %{x}<br>${effY}: %{y}<extra></extra>`,
        };
      });
    }

    const rawX = isBackendData
      ? labels
      : datasetToUse.map((r) => Number(r[effX]) || 0);
    const rawY = isBackendData
      ? values
      : datasetToUse.map((r) => Number(r[effY]) || 0);
    const rawSizes = isBackendData
      ? sizes
      : effSize
        ? datasetToUse.map((r) => Number(r[effSize]) || 0)
        : null;

    const isBinned = Boolean(meta?.binning?.binned && counts?.length);
    const scaledScatterSizes = !isBinned
      ? normalizeMarkerSizes(rawSizes, 7, 32)
      : null;

    return [
      {
        type: "scattergl",
        mode: "markers",
        x: rawX,
        y: rawY,
        marker: isBinned
          ? {
            color: counts,
            colorscale: palette === "coolwarm" ? "RdBu" : "Viridis",
            showscale: true,
            size: 8,
            opacity: 0.9,
            colorbar: { title: "Gęstość", thickness: 12 },
          }
          : {
            color: colorHex || "#10b981",
            size: scaledScatterSizes || 9,
            opacity: 0.82,
            line: {
              color: colorHex ? `${colorHex}dd` : "#047857",
              width: 1,
            },
          },
        customdata: isBinned ? counts : rawSizes || undefined,
        text:
          showValues && !isBinned
            ? rawY.map((v) => (typeof v === "number" ? v.toLocaleString() : v))
            : undefined,
        textposition: showValues ? "top center" : undefined,
        hovertemplate: isBinned
          ? `${effX}: %{x:.2f}<br>${effY}: %{y:.2f}<br><b>Punkty w koszyku: %{customdata}</b><extra></extra>`
          : effSize && rawSizes
            ? `${effX}: %{x}<br>${effY}: %{y}<br><b>${effSize}: %{customdata:,.2f}</b><extra></extra>`
            : `${effX}: %{x}<br>${effY}: %{y}<extra></extra>`,
      },
    ];
  } else if (chartType === "pie") {
    return [
      {
        type: "pie",
        labels: labels.slice(0, 10),
        values: values.slice(0, 10),
        marker: {
          colors: paletteColors,
        },
        textinfo: "label+percent",
        hoverinfo: "label+value+percent",
      },
    ];
  } else if (chartType === "heatmap") {
    const chunks = [];
    for (let i = 0; i < values.length; i += 4) {
      chunks.push(values.slice(i, i + 4));
    }
    return [
      {
        type: "heatmap",
        z:
          chunks.length > 0
            ? chunks
            : [
              [1, 2, 3],
              [4, 5, 6],
            ],
        colorscale:
          palette === "coolwarm"
            ? "RdBu"
            : palette === "vibrant"
              ? "Plasma"
              : [
                [0, theme === "dark" ? "#1e293b" : "#f8fafc"],
                [1, colorHex || "#a855f7"],
              ],
      },
    ];
  }
  return [];
}

/**
 * Budowa konfiguracji układu (layout) dla biblioteki Plotly.js.
 */
export function buildPlotlyLayout({
  effX,
  effY,
  effColor = "",
  effSize = "",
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
  layoutOverrides = null,
}) {
  const isDark = theme === "dark";
  const isMinimal = theme === "minimal";

  const paperBg = isDark ? "#0f172a" : isMinimal ? "#fafaf9" : "#ffffff";
  const plotBg = isDark ? "#1e293b" : isMinimal ? "#fafaf9" : "#ffffff";
  const textColor = isDark ? "#f8fafc" : "#1e293b";
  const gridColor = isDark ? "#334155" : "#e2e8f0";

  const isHorizBar = chartType === "bar" && orientation === "horizontal";
  const hasGroup = Boolean(effColor && effColor !== effX);

  const autoTitle =
    title ||
    `${aggregation.toUpperCase()} ${effY} wg ${effX}${hasGroup ? ` • seria: ${effColor}` : ""
    }${effSize ? ` • rozmiar: ${effSize}` : ""}`;

  const baseLayout = {
    title: {
      text: autoTitle,
      font: { size: 14, color: textColor, weight: "bold" },
    },
    barmode: chartType === "bar" && hasGroup ? "group" : undefined,
    showlegend: hasGroup || chartType === "pie",
    legend: hasGroup
      ? {
        orientation: "h",
        yanchor: "bottom",
        y: 1.02,
        xanchor: "right",
        x: 1,
        font: { size: 11, color: textColor },
      }
      : undefined,
    paper_bgcolor: paperBg,
    plot_bgcolor: plotBg,
    font: { color: textColor },
    xaxis: {
      title: {
        text: isHorizBar
          ? yLabel || `${aggregation.toUpperCase()
          } (${effY})`
          : xLabel || effX,
        font: { color: textColor },
      },
      tickangle: isHorizBar ? 0 : -Number(rotation ?? 45),
      showgrid: showGrid !== false,
      gridcolor: gridColor,
      tickfont: { color: textColor },
    },
    yaxis: {
      title: {
        text: isHorizBar
          ? xLabel || effX
          : yLabel || `${aggregation.toUpperCase()} (${effY})`,
        font: { color: textColor },
      },
      autorange: isHorizBar ? "reversed" : true,
      showgrid: showGrid !== false,
      gridcolor: gridColor,
      tickfont: { color: textColor },
    },
    uirevision: "true",
    datarevision: `${effX}_${effY}_${effColor}_${effSize}_${aggregation}_${chartType}_${colorHex}_${theme}_${palette}_${title}_${xLabel}_${yLabel}_${showGrid}_${showValues}_${rotation}_${orientation}_${sortOrder}_${limit}_${JSON.stringify(layoutOverrides || {})} `,
  };

  if (!layoutOverrides || typeof layoutOverrides !== "object") {
    return baseLayout;
  }

  return {
    ...baseLayout,
    ...layoutOverrides,
    title:
      typeof layoutOverrides.title === "object"
        ? { ...baseLayout.title, ...layoutOverrides.title }
        : layoutOverrides.title !== undefined
          ? { ...baseLayout.title, text: String(layoutOverrides.title) }
          : baseLayout.title,
    xaxis:
      typeof layoutOverrides.xaxis === "object"
        ? { ...baseLayout.xaxis, ...layoutOverrides.xaxis }
        : baseLayout.xaxis,
    yaxis:
      typeof layoutOverrides.yaxis === "object"
        ? { ...baseLayout.yaxis, ...layoutOverrides.yaxis }
        : baseLayout.yaxis,
  };
}