from app.schemas.charts import ChartCodeRequest, ChartFilter
from app.services.charts.aggregation import AGGREGATION_LABELS


def generate_bar_code_polars(
    file_id: str,
    x_col: str,
    y_col: str,
    aggregation: str,
    sort_order: str,
    limit: int | None,
    orientation: str,
    color: str,
    rotation: int,
    show_grid: bool,
    title: str,
    x_label: str | None = None,
    y_label: str | None = None,
) -> str:
    """
    Generuje kod w Pythonie wykorzystujący bibliotekę Polars i Matplotlib.
    """
    agg_name = AGGREGATION_LABELS.get(aggregation, "Wartość")
    lines = [
        "# Wygenerowane automatycznie przez platformę DataFlow Builder (Silnik Polars)",
        "import polars as pl",
        "import matplotlib.pyplot as plt",
        "",
        "# 1. Skanowanie danych zoptymalizowanych w Parquet (LazyFrame)",
        f"lf = pl.scan_parquet('storage/datasets/{file_id}.parquet')",
        "",
        "# 2. Selekcja kolumn i czyszczenie braków",
    ]

    if aggregation != "count":
        lines.append(f"lf = lf.with_columns(pl.col('{y_col}').cast(pl.Float64, strict=False))")
        lines.append(f"lf = lf.drop_nulls(subset=['{x_col}', '{y_col}'])")
    else:
        lines.append(f"lf = lf.drop_nulls(subset=['{x_col}'])")

    lines.append("")
    lines.append(f"# 3. Wielowątkowa agregacja w Polars: {agg_name}")
    lines.append(f"agg_expr = pl.col('{y_col}').{aggregation}().alias('{y_col}')")
    lines.append(f"grouped = lf.group_by('{x_col}').agg(agg_expr)")

    if sort_order == "desc":
        lines.append(f"grouped = grouped.sort(by='{y_col}', descending=True)")
    elif sort_order == "asc":
        lines.append(f"grouped = grouped.sort(by='{y_col}', descending=False)")
    elif sort_order == "alpha":
        lines.append(f"grouped = grouped.sort(by='{x_col}', descending=False)")

    if limit and limit > 0:
        lines.append(f"grouped = grouped.limit({limit})")

    lines.append("")
    lines.append("# 4. Zebranie wyników i rysowanie wykresu")
    lines.append("agg = grouped.collect()")
    lines.append("x_vals = [str(c) for c in agg['" + x_col + "'].to_list()]")
    lines.append("y_vals = agg['" + y_col + "'].to_list()")
    lines.append("")
    lines.append("plt.figure(figsize=(8, 5), dpi=100)")

    if orientation == "horizontal":
        lines.append(f"plt.barh(x_vals[::-1], y_vals[::-1], color='{color}')")
        lines.append(f"plt.xlabel('{y_label or (agg_name + ' ' + y_col)}')")
        lines.append(f"plt.ylabel('{x_label or x_col}')")
    else:
        lines.append(f"plt.bar(x_vals, y_vals, color='{color}')")
        lines.append(f"plt.xlabel('{x_label or x_col}')")
        lines.append(f"plt.ylabel('{y_label or (agg_name + ' ' + y_col)}')")
        lines.append(f"plt.xticks(rotation={rotation}, ha='right')")

    lines.append(f"plt.title('{title}')")
    if show_grid:
        lines.append("plt.grid(True, linestyle='--', alpha=0.5)")
    lines.append("plt.tight_layout()")
    lines.append("plt.show()")

    return "\n".join(lines)


PALETTE_MAP: dict[str, list[str]] = {
    "custom": ["#a855f7", "#3b82f6", "#10b981", "#f59e0b", "#ec4899", "#06b6d4"],
    "vibrant": ["#6366f1", "#ec4899", "#f59e0b", "#10b981", "#3b82f6", "#8b5cf6"],
    "pastel": ["#93c5fd", "#86efac", "#fde047", "#fca5a5", "#d8b4fe", "#f9a8d4"],
    "coolwarm": ["#2563eb", "#38bdf8", "#94a3b8", "#f87171", "#dc2626", "#ea580c"],
}


def _filter_to_polars_line(flt: ChartFilter) -> str | None:
    col = flt.column
    op = (flt.operator or "eq").lower()
    val = flt.value

    op_map = {
        "eq": "==",
        "==": "==",
        "neq": "!=",
        "!=": "!=",
        "gt": ">",
        ">": ">",
        "gte": ">=",
        ">=": ">=",
        "lt": "<",
        "<": "<",
        "lte": "<=",
        "<=": "<=",
    }
    if op in op_map:
        return f"lf = lf.filter(pl.col({col!r}) {op_map[op]} {val!r})"
    if op in ("contains", "like"):
        text = f"pl.col({col!r}).cast(pl.String)"
        return f"lf = lf.filter({text}.str.contains({str(val)!r}, literal=True))"
    if op == "in":
        items = val if isinstance(val, list) else [val]
        return f"lf = lf.filter(pl.col({col!r}).is_in({items!r}))"
    if op == "not_in":
        items = val if isinstance(val, list) else [val]
        return f"lf = lf.filter(~pl.col({col!r}).is_in({items!r}))"
    if op in ("is_null", "null"):
        return f"lf = lf.filter(pl.col({col!r}).is_null())"
    if op == "not_null":
        return f"lf = lf.filter(pl.col({col!r}).is_not_null())"
    return None


def generate_plotly_code_polars(req: ChartCodeRequest) -> str:
    """
    Generuje wykonywalny w Sandboxie skrypt Pythona (Polars + Plotly Graph Objects)
    dla wszystkich typów wykresów, filtrów, grupowania i kodowania rozmiaru.
    """
    chart_type = (req.chart_type or "bar").lower()
    if chart_type in ("scatter", "box"):
        agg_norm = "raw"
    elif chart_type == "heatmap" and not (req.group_col and req.group_col != req.x_col):
        agg_norm = "count"
    else:
        agg_norm = (req.aggregation or "sum").lower()
    if agg_norm == "none":
        agg_norm = "raw"

    eff_group = req.group_col if (req.group_col and req.group_col != req.x_col) else None
    if chart_type == "heatmap" and not eff_group and req.y_col != req.x_col:
        group_keys = [req.x_col, req.y_col]
    else:
        group_keys = [req.x_col, eff_group] if eff_group else [req.x_col]

    out_y_col = "__agg_value__" if req.y_col in group_keys else req.y_col
    has_size = bool(req.size_col)
    size_alias = "__size_value__"

    agg_label = AGGREGATION_LABELS.get(agg_norm, "Wartość")
    auto_title = req.title or f"{agg_norm.upper()} {req.y_col} wg {req.x_col}"
    x_title = req.x_label or req.x_col
    y_title = req.y_label or (req.y_col if agg_norm == "raw" else f"{agg_label} ({req.y_col})")
    palette_colors = PALETTE_MAP.get(req.palette, PALETTE_MAP["custom"])

    is_dark = req.theme == "dark"
    is_minimal = req.theme == "minimal"
    paper_bg = "#0f172a" if is_dark else ("#fafaf9" if is_minimal else "#ffffff")
    plot_bg = "#1e293b" if is_dark else ("#fafaf9" if is_minimal else "#ffffff")
    text_color = "#f8fafc" if is_dark else "#1e293b"
    grid_color = "#334155" if is_dark else "#e2e8f0"

    lines = [
        "# Skrypt wygenerowany przez DataFlow Builder (Polars + Plotly — zgodny z Sandboxem)",
        "import polars as pl",
        "import plotly.graph_objects as go",
        "",
    ]

    if req.file_id:
        lines.extend(
            [
                f"# W Sandboxie ramka `df` ({req.file_id}) jest już załadowana automatycznie.",
                "if 'df' not in globals() or df is None:",
                f"    df = pl.read_parquet({f'storage/datasets/{req.file_id}.parquet'!r})",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "if 'df' not in globals() or df is None:",
                "    df = pl.DataFrame({",
                f"        {req.x_col!r}: ['Północ', 'Południe', 'Wschód', 'Zachód'],",
                f"        {req.y_col!r}: [145000.0, 230000.0, 95000.0, 185000.0],",
                "    })",
                "",
            ]
        )

    lines.append("# 1. Potok przetwarzania Polars LazyFrame")
    lines.append("lf = df.lazy()")

    if req.filters:
        for flt in req.filters:
            f_line = _filter_to_polars_line(flt)
            if f_line:
                lines.append(f_line)

    drop_cols = list(dict.fromkeys([*group_keys, req.y_col]))
    if agg_norm == "raw":
        lines.append(f"lf = lf.with_columns(pl.col({req.y_col!r}).cast(pl.Float64, strict=False))")
        lines.append(f"lf = lf.drop_nulls(subset={drop_cols!r})")
        select_items = [f"pl.col({k!r})" for k in group_keys]
        if out_y_col != req.y_col:
            select_items.append(f"pl.col({req.y_col!r}).alias({out_y_col!r})")
        else:
            select_items.append(f"pl.col({req.y_col!r})")
        if has_size:
            select_items.append(
                f"pl.col({req.size_col!r}).cast(pl.Float64, strict=False)"
                f".fill_null(0.0).alias({size_alias!r})"
            )
        lines.append(f"lf = lf.select([{', '.join(select_items)}])")
    else:
        if agg_norm != "count":
            lines.append(
                f"lf = lf.with_columns(pl.col({req.y_col!r}).cast(pl.Float64, strict=False))"
            )
            lines.append(f"lf = lf.drop_nulls(subset={drop_cols!r})")
        else:
            lines.append(f"lf = lf.drop_nulls(subset={group_keys!r})")

        agg_Method = (
            agg_norm if agg_norm in ("sum", "mean", "count", "min", "max", "median") else "sum"
        )
        agg_exprs = [f"pl.col({req.y_col!r}).{agg_Method}().alias({out_y_col!r})"]
        if has_size:
            size_col_expr = (
                f"pl.col({req.size_col!r})"
                if agg_Method == "count"
                else f"pl.col({req.size_col!r}).cast(pl.Float64, strict=False)"
            )
            agg_exprs.append(f"{size_col_expr}.{agg_Method}().fill_null(0.0).alias({size_alias!r})")
        lines.append(f"lf = lf.group_by({group_keys!r}).agg([{', '.join(agg_exprs)}])")

    if req.sort_order == "desc":
        lines.append(f"lf = lf.sort(by={out_y_col!r}, descending=True)")
    elif req.sort_order == "asc":
        lines.append(f"lf = lf.sort(by={out_y_col!r}, descending=False)")
    elif req.sort_order == "alpha":
        lines.append(f"lf = lf.sort(by={group_keys!r}, descending=False)")
    elif eff_group:
        lines.append(f"lf = lf.sort(by={group_keys!r})")

    if req.limit and req.limit > 0 and not eff_group:
        lines.append(f"lf = lf.limit({req.limit})")

    lines.append("agg = lf.collect()")
    lines.append("")

    if has_size:
        lines.extend(
            [
                "def _scale_sizes(vals, min_px=7, max_px=30):",
                "    if not vals:",
                "        return []",
                "    lo, hi = min(vals), max(vals)",
                "    if hi == lo:",
                "        return [(min_px + max_px) // 2 for _ in vals]",
                "    return [round(min_px + (v - lo) / (hi - lo) * (max_px - min_px)) for v in vals]",  # noqa: E501
                "",
            ]
        )

    lines.append("# 2. Budowa interaktywnej figury Plotly")
    lines.append("fig = go.Figure()")
    lines.append(f"palette = {palette_colors!r}")

    is_horiz = chart_type in ("bar", "box") and req.orientation == "horizontal"

    if chart_type == "pie":
        lines.extend(
            [
                "pie_df = agg.head(10)",
                "fig.add_trace(go.Pie(",
                f"    labels=[str(v) for v in pie_df[{req.x_col!r}].to_list()],",
                f"    values=pie_df[{out_y_col!r}].to_list(),",
                "    marker={'colors': palette},",
                "    textinfo='label+percent',",
                "))",
            ]
        )
    elif chart_type == "heatmap":
        hm_row_col = eff_group if eff_group else req.y_col
        lines.extend(
            [
                f"x_labels = [str(v) for v in agg[{req.x_col!r}].unique(maintain_order=True).head(20).to_list()]",  # noqa: E501
                f"y_labels = [str(v) for v in agg[{hm_row_col!r}].unique(maintain_order=True).head(20).to_list()]",  # noqa: E501
                f"cell_map = {{(str(r[{req.x_col!r}]), str(r[{hm_row_col!r}])): float(r[{out_y_col!r}] or 0) for r in agg.to_dicts()}}",  # noqa: E501
                "z_matrix = [[cell_map.get((xl, yl), 0.0) for xl in x_labels] for yl in y_labels]",
                "fig.add_trace(go.Heatmap(x=x_labels, y=y_labels, z=z_matrix, colorscale='Viridis'))",  # noqa: E501
            ]
        )
    elif eff_group:
        lines.extend(
            [
                f"groups = agg[{eff_group!r}].unique(maintain_order=True).head(20).to_list()",
                "for idx, g_val in enumerate(groups):",
                f"    sub = agg.filter(pl.col({eff_group!r}) == g_val)",
            ]
        )
        if req.limit and req.limit > 0:
            lines.append(f"    sub = sub.head({req.limit})")
        lines.extend(
            [
                f"    xs = sub[{req.x_col!r}].to_list()",
                f"    ys = sub[{out_y_col!r}].to_list()",
                "    col = palette[idx % len(palette)]",
            ]
        )
        size_arg = f"_scale_sizes(sub[{size_alias!r}].to_list())" if has_size else "9"
        if chart_type == "bar":
            x_expr, y_expr = ("ys", "xs") if is_horiz else ("xs", "ys")
            orient = "'h'" if is_horiz else "'v'"
            lines.append(
                f"    fig.add_trace(go.Bar(name=str(g_val), x={x_expr}, y={y_expr}, "
                f"orientation={orient}, marker_color=col))"
            )
        elif chart_type == "line":
            lines.append(
                "    fig.add_trace(go.Scatter(name=str(g_val), x=xs, y=ys, "
                f"mode='lines+markers', line={{'color': col, 'width': 2.5}}, "
                f"marker={{'color': col, 'size': {size_arg if has_size else '7'}}}))"
            )
        elif chart_type == "box":
            x_expr, y_expr = ("ys", "xs") if (req.orientation == "horizontal") else ("xs", "ys")
            orient = "'h'" if req.orientation == "horizontal" else "'v'"
            lines.append(
                f"    fig.add_trace(go.Box(name=str(g_val), x={x_expr}, y={y_expr}, "
                f"orientation={orient}, marker_color=col))"
            )
        else:
            lines.append(
                "    fig.add_trace(go.Scatter(name=str(g_val), x=xs, y=ys, "
                f"mode='markers', marker={{'color': col, 'size': {size_arg}, 'opacity': 0.85}}))"
            )
    else:
        lines.append(f"xs = agg[{req.x_col!r}].to_list()")
        lines.append(f"ys = agg[{out_y_col!r}].to_list()")
        size_arg = f"_scale_sizes(agg[{size_alias!r}].to_list())" if has_size else "9"
        if chart_type == "bar":
            x_expr, y_expr = ("ys", "xs") if is_horiz else ("xs", "ys")
            orient = "'h'" if is_horiz else "'v'"
            lines.append(
                f"fig.add_trace(go.Bar(x={x_expr}, y={y_expr}, "
                f"orientation={orient}, marker_color={req.color!r}))"
            )
        elif chart_type == "line":
            lines.append(
                f"fig.add_trace(go.Scatter(x=xs, y=ys, mode='lines+markers', "
                f"line={{'color': {req.color!r}, 'width': 3}}, "
                f"marker={{'color': {req.color!r}, 'size': {size_arg if has_size else '8'}}}))"
            )
        elif chart_type == "box":
            x_expr, y_expr = ("ys", "xs") if (req.orientation == "horizontal") else ("xs", "ys")
            orient = "'h'" if req.orientation == "horizontal" else "'v'"
            lines.append(
                f"fig.add_trace(go.Box(x={x_expr}, y={y_expr}, "
                f"orientation={orient}, marker_color={req.color!r}))"
            )
        else:
            lines.append(
                f"fig.add_trace(go.Scatter(x=xs, y=ys, mode='markers', "
                f"marker={{'color': {req.color!r}, 'size': {size_arg}, 'opacity': 0.85}}))"
            )

    eff_x_title, eff_y_title = (y_title, x_title) if is_horiz else (x_title, y_title)
    tick_angle = 0 if is_horiz else -int(req.rotation)

    lines.extend(
        [
            "",
            "fig.update_layout(",
            f"    title={auto_title!r},",
            f"    paper_bgcolor={paper_bg!r},",
            f"    plot_bgcolor={plot_bg!r},",
            f"    font={{'color': {text_color!r}}},",
            f"    barmode={'group' if (chart_type == 'bar' and eff_group) else None!r},",
            f"    boxmode={'group' if (chart_type == 'box' and eff_group) else None!r},",
            f"    xaxis={{'title': {eff_x_title!r}, 'tickangle': {tick_angle}, "
            f"'showgrid': {req.show_grid!r}, 'gridcolor': {grid_color!r}}},",
            f"    yaxis={{'title': {eff_y_title!r}, 'showgrid': {req.show_grid!r}, "
            f"'gridcolor': {grid_color!r}}},",
            ")",
            "print(f'Wygenerowano wykres dla {len(agg)} wierszy.')",
        ]
    )

    return "\n".join(lines)
