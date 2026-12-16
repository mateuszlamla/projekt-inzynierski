import { MULTI_PALETTES, SAMPLE_DATASET } from "./chartConstants.js";

function pyStr(val) {
    return JSON.stringify(String(val ?? ""));
}

function pyVal(val) {
    if (val === null || val === undefined) return "None";
    if (typeof val === "boolean") return val ? "True" : "False";
    if (typeof val === "number") return Number.isFinite(val) ? String(val) : "0";
    if (Array.isArray(val)) return `[${val.map(pyVal).join(", ")}]`;
    return pyStr(val);
}

function filterToPolarsLine(flt) {
    if (!flt || !flt.column) return null;
    const col = pyStr(flt.column);
    const op = String(flt.operator || "eq").toLowerCase();
    const val = flt.value;

    const opMap = {
        eq: "==",
        "==": "==",
        neq: "!=",
        "!=": "!=",
        gt: ">",
        ">": ">",
        gte: ">=",
        ">=": ">=",
        lt: "<",
        "<": "<",
        lte: "<=",
        "<=": "<=",
    };

    if (opMap[op]) {
        return `lf = lf.filter(pl.col(${col}) ${opMap[op]} ${pyVal(val)})`;
    }
    if (op === "contains" || op === "like") {
        return `lf = lf.filter(pl.col(${col}).cast(pl.String).str.contains(${pyStr(val)}))`;
    }
    if (op === "in") {
        const arr = Array.isArray(val) ? val : [val];
        return `lf = lf.filter(pl.col(${col}).is_in(${pyVal(arr)}))`;
    }
    if (op === "not_in") {
        const arr = Array.isArray(val) ? val : [val];
        return `lf = lf.filter(~pl.col(${col}).is_in(${pyVal(arr)}))`;
    }
    if (op === "is_null" || op === "null") {
        return `lf = lf.filter(pl.col(${col}).is_null())`;
    }
    if (op === "not_null") {
        return `lf = lf.filter(pl.col(${col}).is_not_null())`;
    }
    return null;
}

/**
 * Generuje wykonywalny w Sandboxie kod Pythona (Polars + Plotly Graph Objects)
 * z bieżącej specyfikacji wykresu.
 */
export function generatePolarsPlotlyCode(
    spec,
    { fileId = null, fileName = null } = {}
) {
    const chartType = (spec.chartType || "bar").toLowerCase();
    const xCol = spec.xAxis || "region";
    const yCol = spec.yAxis || "sprzedaz_pln";
    const effGroup =
        spec.groupCol && spec.groupCol !== xCol ? spec.groupCol : "";
    const sizeCol = spec.sizeCol || "";

    const aggNorm =
        chartType === "scatter" || chartType === "box"
            ? "raw"
            : chartType === "heatmap" && !effGroup
                ? "count"
                : (spec.aggregation || "sum").toLowerCase();

    const groupKeys =
        chartType === "heatmap" && !effGroup && yCol !== xCol
            ? [xCol, yCol]
            : effGroup
                ? [xCol, effGroup]
                : [xCol];
    const outYCol = groupKeys.includes(yCol) ? "__agg_value__" : yCol;
    const sizeAlias = "__size_value__";

    const limitNum =
        spec.limit && spec.limit !== "all" ? parseInt(spec.limit, 10) : null;
    const colorHex = spec.colorHex || "#a855f7";
    const paletteColors = MULTI_PALETTES[spec.palette] || MULTI_PALETTES.custom;

    const isDark = spec.theme === "dark";
    const isMinimal = spec.theme === "minimal";
    const paperBg = isDark ? "#0f172a" : isMinimal ? "#fafaf9" : "#ffffff";
    const plotBg = isDark ? "#1e293b" : isMinimal ? "#fafaf9" : "#ffffff";
    const textColor = isDark ? "#f8fafc" : "#1e293b";
    const gridColor = isDark ? "#334155" : "#e2e8f0";

    const autoTitle =
        spec.title ||
        `${(spec.aggregation || "sum").toUpperCase()} ${yCol} wg ${xCol}${effGroup ? ` • seria: ${effGroup}` : ""
        }${sizeCol ? ` • rozmiar: ${sizeCol}` : ""}`;

    const xTitle = spec.xLabel || xCol;
    const yTitle =
        spec.yLabel ||
        (aggNorm === "raw"
            ? yCol
            : `${(spec.aggregation || "sum").toUpperCase()} (${yCol})`);

    const lines = [
        "# Skrypt wygenerowany przez DataFlow Builder (Polars + Plotly — gotowy do uruchomienia w Sandboxie)",
        "import polars as pl",
        "import plotly.graph_objects as go",
        "",
    ];

    if (fileId) {
        lines.push(
            `# Aktywny zbiór: ${fileName || fileId} (zmienna \`df\` jest wstrzykiwana automatycznie przez Sandbox)`
        );
        lines.push("if 'df' not in globals() or df is None:");
        lines.push(
            `    df = pl.read_parquet(${pyStr(`storage/datasets/${fileId}.parquet`)})`
        );
        lines.push("");
    } else {
        lines.push(
            "# Tryb demonstracyjny (brak wgranego pliku CSV — budujemy przykładową ramkę Polars)"
        );
        lines.push("if 'df' not in globals() or df is None:");
        lines.push(`    df = pl.DataFrame(${JSON.stringify(SAMPLE_DATASET)})`);
        lines.push("");
    }

    lines.push("# 1. Potok przetwarzania w Polars (LazyFrame)");
    lines.push("lf = df.lazy()");

    if (Array.isArray(spec.filters)) {
        for (const flt of spec.filters) {
            const fLine = filterToPolarsLine(flt);
            if (fLine) lines.push(fLine);
        }
    }

    const uniqueDropCols = [...new Set([...groupKeys, yCol])];

    if (aggNorm === "raw") {
        lines.push(
            `lf = lf.with_columns(pl.col(${pyStr(yCol)}).cast(pl.Float64, strict=False))`
        );
        lines.push(`lf = lf.drop_nulls(subset=${pyVal(uniqueDropCols)})`);
        const selectExprs = groupKeys.map((k) => `pl.col(${pyStr(k)})`);
        selectExprs.push(
            outYCol !== yCol
                ? `pl.col(${pyStr(yCol)}).alias(${pyStr(outYCol)})`
                : `pl.col(${pyStr(yCol)})`
        );
        if (sizeCol) {
            selectExprs.push(
                `pl.col(${pyStr(sizeCol)}).cast(pl.Float64, strict=False).fill_null(0.0).alias(${pyStr(sizeAlias)})`
            );
        }
        lines.push(`lf = lf.select([${selectExprs.join(", ")}])`);
    } else {
        if (aggNorm !== "count") {
            lines.push(
                `lf = lf.with_columns(pl.col(${pyStr(yCol)}).cast(pl.Float64, strict=False))`
            );
            lines.push(`lf = lf.drop_nulls(subset=${pyVal(uniqueDropCols)})`);
        } else {
            lines.push(`lf = lf.drop_nulls(subset=${pyVal(groupKeys)})`);
        }

        const validMethods = ["sum", "mean", "count", "min", "max", "median"];
        const aggMethod = validMethods.includes(aggNorm) ? aggNorm : "sum";
        const aggExprs = [
            `pl.col(${pyStr(yCol)}).${aggMethod}().alias(${pyStr(outYCol)})`,
        ];
        if (sizeCol) {
            const sizeBase =
                aggMethod === "count"
                    ? `pl.col(${pyStr(sizeCol)})`
                    : `pl.col(${pyStr(sizeCol)}).cast(pl.Float64, strict=False)`;
            aggExprs.push(
                `${sizeBase}.${aggMethod}().fill_null(0.0).alias(${pyStr(sizeAlias)})`
            );
        }
        lines.push(
            `lf = lf.group_by(${pyVal(groupKeys)}).agg([${aggExprs.join(", ")}])`
        );
    }

    if (spec.sortOrder === "desc") {
        lines.push(`lf = lf.sort(by=${pyStr(outYCol)}, descending=True)`);
    } else if (spec.sortOrder === "asc") {
        lines.push(`lf = lf.sort(by=${pyStr(outYCol)}, descending=False)`);
    } else if (spec.sortOrder === "alpha") {
        lines.push(`lf = lf.sort(by=${pyVal(groupKeys)}, descending=False)`);
    } else if (effGroup) {
        lines.push(`lf = lf.sort(by=${pyVal(groupKeys)})`);
    }

    if (limitNum && limitNum > 0 && !effGroup) {
        lines.push(`lf = lf.limit(${limitNum})`);
    }

    lines.push("agg = lf.collect()");
    lines.push("");

    if (sizeCol) {
        lines.push("def _scale_sizes(vals, min_px=7, max_px=30):");
        lines.push("    if not vals:");
        lines.push("        return []");
        lines.push("    lo, hi = min(vals), max(vals)");
        lines.push("    if hi == lo:");
        lines.push("        return [(min_px + max_px) // 2 for _ in vals]");
        lines.push(
            "    return [round(min_px + (v - lo) / (hi - lo) * (max_px - min_px)) for v in vals]"
        );
        lines.push("");
    }

    lines.push("# 2. Budowa interaktywnej figury Plotly");
    lines.push("fig = go.Figure()");
    lines.push(`palette = ${pyVal(paletteColors)}`);

    const isHoriz =
        (chartType === "bar" || chartType === "box") &&
        spec.orientation === "horizontal";

    if (chartType === "pie") {
        lines.push("pie_df = agg.head(10)");
        lines.push("fig.add_trace(go.Pie(");
        lines.push(`    labels=[str(v) for v in pie_df[${pyStr(xCol)}].to_list()],`);
        lines.push(`    values=pie_df[${pyStr(outYCol)}].to_list(),`);
        lines.push("    marker={'colors': palette},");
        lines.push("    textinfo='label+percent',");
        lines.push("))");
    } else if (chartType === "heatmap") {
        const hmRowCol = effGroup || yCol;
        lines.push(
            `x_labels = [str(v) for v in agg[${pyStr(xCol)}].unique(maintain_order=True).head(20).to_list()]`
        );
        lines.push(
            `y_labels = [str(v) for v in agg[${pyStr(hmRowCol)}].unique(maintain_order=True).head(20).to_list()]`
        );
        lines.push(
            `cell_map = {(str(r[${pyStr(xCol)}]), str(r[${pyStr(hmRowCol)}])): float(r[${pyStr(outYCol)}] or 0) for r in agg.to_dicts()}`
        );
        lines.push(
            "z_matrix = [[cell_map.get((xl, yl), 0.0) for xl in x_labels] for yl in y_labels]"
        );
        lines.push(
            "fig.add_trace(go.Heatmap(x=x_labels, y=y_labels, z=z_matrix, colorscale='Viridis'))"
        );
    } else if (effGroup) {
        lines.push(
            `groups = agg[${pyStr(effGroup)}].unique(maintain_order=True).head(20).to_list()`
        );
        lines.push("for idx, g_val in enumerate(groups):");
        lines.push(`    sub = agg.filter(pl.col(${pyStr(effGroup)}) == g_val)`);
        if (limitNum && limitNum > 0) {
            lines.push(`    sub = sub.head(${limitNum})`);
        }
        lines.push(`    xs = sub[${pyStr(xCol)}].to_list()`);
        lines.push(`    ys = sub[${pyStr(outYCol)}].to_list()`);
        lines.push("    col = palette[idx % len(palette)]");

        const sizeExpr = sizeCol
            ? `_scale_sizes(sub[${pyStr(sizeAlias)}].to_list())`
            : "9";

        if (chartType === "bar") {
            const [xArg, yArg] = isHoriz ? ["ys", "xs"] : ["xs", "ys"];
            const orient = isHoriz ? "'h'" : "'v'";
            lines.push(
                `    fig.add_trace(go.Bar(name=str(g_val), x=${xArg}, y=${yArg}, orientation=${orient}, marker_color=col))`
            );
        } else if (chartType === "line") {
            lines.push(
                `    fig.add_trace(go.Scatter(name=str(g_val), x=xs, y=ys, mode='lines+markers', line={'color': col, 'width': 2.5}, marker={'color': col, 'size': ${sizeCol ? sizeExpr : "7"}}))`
            );
        } else if (chartType === "box") {
            const [xArg, yArg] = isHoriz ? ["ys", "xs"] : ["xs", "ys"];
            const orient = isHoriz ? "'h'" : "'v'";
            lines.push(
                `fig.add_trace(go.Box(x=${xArg}, y=${yArg}, orientation=${orient}, marker_color=${pyStr(colorHex)}))`
            );
        } else {
            lines.push(
                `    fig.add_trace(go.Scatter(name=str(g_val), x=xs, y=ys, mode='markers', marker={'color': col, 'size': ${sizeExpr}, 'opacity': 0.85}))`
            );
        }
    } else {
        lines.push(`xs = agg[${pyStr(xCol)}].to_list()`);
        lines.push(`ys = agg[${pyStr(outYCol)}].to_list()`);
        const sizeExpr = sizeCol
            ? `_scale_sizes(agg[${pyStr(sizeAlias)}].to_list())`
            : "9";

        if (chartType === "bar") {
            const [xArg, yArg] = isHoriz ? ["ys", "xs"] : ["xs", "ys"];
            const orient = isHoriz ? "'h'" : "'v'";
            lines.push(
                `fig.add_trace(go.Bar(x=${xArg}, y=${yArg}, orientation=${orient}, marker_color=${pyStr(colorHex)}))`
            );
        } else if (chartType === "line") {
            lines.push(
                `fig.add_trace(go.Scatter(x=xs, y=ys, mode='lines+markers', line={'color': ${pyStr(colorHex)}, 'width': 3}, marker={'color': ${pyStr(colorHex)}, 'size': ${sizeCol ? sizeExpr : "8"}}))`
            );
        } else if (chartType === "box") {
            const [xArg, yArg] = isHoriz ? ["ys", "xs"] : ["xs", "ys"];
            const orient = isHoriz ? "'h'" : "'v'";
            lines.push(
                `fig.add_trace(go.Box(x=${xArg}, y=${yArg}, orientation=${orient}, marker_color=${pyStr(colorHex)}))`
            );
        } else {
            lines.push(
                `fig.add_trace(go.Scatter(x=xs, y=ys, mode='markers', marker={'color': ${pyStr(colorHex)}, 'size': ${sizeExpr}, 'opacity': 0.85}))`
            );
        }
    }

    const [effXTitle, effYTitle] = isHoriz
        ? [yTitle, xTitle]
        : [xTitle, yTitle];
    const tickAngle = isHoriz ? 0 : -Number(spec.rotation ?? 45);
    const showGridPy = pyVal(spec.showGrid !== false);

    lines.push("");
    lines.push("fig.update_layout(");
    lines.push(`    title=${pyStr(autoTitle)},`);
    lines.push(`    paper_bgcolor=${pyStr(paperBg)},`);
    lines.push(`    plot_bgcolor=${pyStr(plotBg)},`);
    lines.push(`    font={'color': ${pyStr(textColor)}},`);
    if (chartType === "bar" && effGroup) {
        lines.push("    barmode='group',");
    }
    if (chartType === "box" && effGroup) {
        lines.push("    boxmode='group',");
    }
    lines.push(
        `    xaxis={'title': ${pyStr(effXTitle)}, 'tickangle': ${tickAngle}, 'showgrid': ${showGridPy}, 'gridcolor': ${pyStr(gridColor)}},`
    );
    lines.push(
        `    yaxis={'title': ${pyStr(effYTitle)}, 'showgrid': ${showGridPy}, 'gridcolor': ${pyStr(gridColor)}},`
    );
    lines.push(")");
    lines.push("print(f'Wygenerowano wykres dla {len(agg)} wierszy.')");

    return lines.join("\n");
}