"""
Statyczne wykresy PNG (matplotlib) zwracane jako base64.
"""

import base64
import io

import matplotlib
import numpy as np

matplotlib.use("agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402

from app.exceptions import InvalidRequestError  # noqa: E402
from app.schemas.charts import BarChartRequest, ChartRenderRequest  # noqa: E402
from app.services.charts.aggregation import AGGREGATION_LABELS  # noqa: E402
from app.services.formatting import format_number  # noqa: E402

# Przy większej liczbie punktów podpisy osi X nachodzą na siebie, więc pokazujemy co n-ty
MAX_LINE_X_LABELS = 12
MAX_STATIC_SCATTER_POINTS = 4000

PALETTE_COLORS: dict[str, list[str]] = {
    "custom": ["#a855f7", "#3b82f6", "#10b981", "#f59e0b", "#ec4899", "#06b6d4"],
    "vibrant": ["#6366f1", "#ec4899", "#f59e0b", "#10b981", "#3b82f6", "#8b5cf6"],
    "pastel": ["#93c5fd", "#86efac", "#fde047", "#fca5a5", "#d8b4fe", "#f9a8d4"],
    "coolwarm": ["#2563eb", "#38bdf8", "#94a3b8", "#f87171", "#dc2626", "#ea580c"],
}


def _format_value_axis(axis) -> None:
    """
    Podpisy osi liczbowej w polskim zapisie (40 000 000, 0,5) zamiast domyślnej
    notacji naukowej matplotlib z mnożnikiem w rogu (np. „1e7”).
    """
    axis.set_major_formatter(FuncFormatter(lambda value, _pos: format_number(float(value))))


def _figure_to_base64(dpi: int) -> str:
    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=dpi)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


def _apply_theme(fig, ax, theme: str) -> tuple[str, str]:
    """Ustawia tło, osie i znaczniki; zwraca (kolor tekstu, kolor siatki)."""
    if theme == "dark":
        fig.patch.set_facecolor("#0f172a")
        ax.set_facecolor("#1e293b")
        ax.tick_params(colors="#cbd5e1", labelsize=9)
        for spine in ax.spines.values():
            spine.set_color("#475569")
        return "#f8fafc", "#334155"
    if theme == "minimal":
        fig.patch.set_facecolor("#ffffff")
        ax.set_facecolor("#ffffff")
        for spine in ["top", "right"]:
            ax.spines[spine].set_visible(False)
        for spine in ["left", "bottom"]:
            ax.spines[spine].set_color("#94a3b8")
        ax.tick_params(colors="#475569", labelsize=9)
        return "#0f172a", "#f1f5f9"
    # white / domyślny
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#f8fafc")
    for spine in ax.spines.values():
        spine.set_color("#cbd5e1")
    ax.tick_params(colors="#334155", labelsize=9)
    return "#0f172a", "#e2e8f0"


def _resolve_palette_colors(palette: str | None, fallback_color: str, count: int) -> list:
    """Zwraca listę `count` kolorów dla wybranej palety (własnej lub Matplotlib cmap)."""
    num_items = max(1, count)
    if not palette or palette == "custom":
        base = PALETTE_COLORS["custom"]
        return [base[i % len(base)] for i in range(num_items)]
    if palette in PALETTE_COLORS:
        cols = PALETTE_COLORS[palette]
        return [cols[i % len(cols)] for i in range(num_items)]
    try:
        cmap = plt.get_cmap(palette)
        if getattr(cmap, "N", 256) <= 20:
            return [cmap(i % cmap.N) for i in range(num_items)]
        return [
            cmap(i / max(1, num_items - 1)) if num_items > 1 else cmap(0.5)
            for i in range(num_items)
        ]
    except Exception:
        return [fallback_color for _ in range(num_items)]


def _is_all_numeric(values: list) -> bool:
    return bool(values) and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) for v in values
    )


def _bar_colors(palette: str | None, color: str, count: int):
    if not palette or palette == "custom":
        return color
    return _resolve_palette_colors(palette, color, count)


def render_bar_png(
    cats: list[str],
    vals: list[float],
    req: BarChartRequest,
    title: str,
    x_label: str,
    y_label: str,
) -> str:
    fig, ax = plt.subplots(figsize=(8, 5), dpi=120)
    try:
        text_color, grid_color = _apply_theme(fig, ax, req.theme)
        bar_colors = _bar_colors(req.palette, req.color, len(cats))
        value_fmt = "%.1f" if req.aggregation == "mean" else "%g"

        if req.orientation == "horizontal":
            if isinstance(bar_colors, list):
                bar_colors = bar_colors[::-1]
            bars = ax.barh(
                cats[::-1], vals[::-1], color=bar_colors, edgecolor="none", alpha=0.9, height=0.6
            )
            if req.show_grid:
                ax.grid(True, axis="x", linestyle="--", alpha=0.6, color=grid_color)
            ax.set_xlabel(y_label, color=text_color, fontsize=10, fontweight="600")
            ax.set_ylabel(x_label, color=text_color, fontsize=10, fontweight="600")
            _format_value_axis(ax.xaxis)
            if req.show_values:
                ax.bar_label(bars, fmt=value_fmt, padding=4, color=text_color, fontsize=8)
        else:
            bars = ax.bar(cats, vals, color=bar_colors, edgecolor="none", alpha=0.9, width=0.6)
            if req.show_grid:
                ax.grid(True, axis="y", linestyle="--", alpha=0.6, color=grid_color)
            ax.set_xlabel(x_label, color=text_color, fontsize=10, fontweight="600")
            ax.set_ylabel(y_label, color=text_color, fontsize=10, fontweight="600")
            ax.tick_params(axis="x", rotation=req.rotation)
            _format_value_axis(ax.yaxis)
            if req.show_values:
                ax.bar_label(bars, fmt=value_fmt, padding=3, color=text_color, fontsize=8)

        ax.set_title(title, color=text_color, fontsize=12, fontweight="bold", pad=14)
        plt.tight_layout()
        return _figure_to_base64(dpi=120)
    finally:
        plt.close(fig)


def render_line_png(cats: list, vals: list[float], x_col: str, y_col: str) -> str:
    fig = plt.figure(figsize=(6, 4))
    try:
        few_points = len(cats) <= 50
        plt.plot(
            cats,
            vals,
            marker="o" if few_points else "",
            color="#2563eb",
            linewidth=2,
            markersize=5 if few_points else 0,
        )
        plt.xlabel(x_col)
        plt.ylabel(y_col)
        plt.title(f"{y_col} wg {x_col}")
        plt.xticks(rotation=45, ha="right")
        if len(cats) > MAX_LINE_X_LABELS:
            plt.gca().xaxis.set_major_locator(MaxNLocator(MAX_LINE_X_LABELS))
        _format_value_axis(plt.gca().yaxis)
        plt.grid(True, linestyle="--", alpha=0.5)
        plt.tight_layout()
        return _figure_to_base64(dpi=100)
    finally:
        plt.close(fig)


def render_regression_png(
    x, y, line_x, line_y, x_col: str, y_col: str, r2: float, points_label: str = "Dane"
) -> str:
    fig = plt.figure(figsize=(6, 4))
    try:
        plt.scatter(x, y, color="#64748b", alpha=0.6, label=points_label)
        plt.plot(line_x, line_y, color="#eab308", linewidth=2.5, label="Linia trendu")
        plt.xlabel(x_col)
        plt.ylabel(y_col)
        plt.title(f"Regresja liniowa: {y_col} vs {x_col} (R^2 = {r2:.2f})")
        plt.grid(True, linestyle="--", alpha=0.4)
        _format_value_axis(plt.gca().xaxis)
        _format_value_axis(plt.gca().yaxis)
        plt.legend()
        plt.tight_layout()
        return _figure_to_base64(dpi=100)
    finally:
        plt.close(fig)


def _scale_marker_areas(
    sizes: list[float] | None, default_area: float = 48.0
) -> list[float] | float:
    if not sizes:
        return default_area
    arr = np.asarray([float(v) if v is not None else 0.0 for v in sizes], dtype=np.float64)
    if len(arr) == 0:
        return default_area
    lo, hi = float(np.min(arr)), float(np.max(arr))
    if hi <= lo:
        return [default_area for _ in sizes]
    scaled = 24.0 + ((arr - lo) / (hi - lo)) * 220.0
    return scaled.tolist()


def _label_or_default(value: str | None, default: str) -> str:
    return value.strip() if value and value.strip() else default


def _render_grouped_bars(
    ax,
    series: list[dict],
    req: ChartRenderRequest,
    palette_cols: list[str],
    text_color: str,
    grid_color: str,
    x_label: str,
    y_label: str,
) -> None:
    all_cats: list[str] = []
    seen = set()
    for s in series:
        for cx in s["x"]:
            sc = str(cx)
            if sc not in seen:
                seen.add(sc)
                all_cats.append(sc)

    n_groups = max(1, len(series))
    indices = np.arange(len(all_cats))
    bar_w = min(0.8 / n_groups, 0.35)
    is_horiz = req.orientation == "horizontal"

    for idx, s in enumerate(series):
        val_map = {str(k): float(v) for k, v in zip(s["x"], s["y"], strict=False)}
        s_vals = [val_map.get(c, 0.0) for c in all_cats]
        offset = (idx - (n_groups - 1) / 2.0) * bar_w
        col = palette_cols[idx % len(palette_cols)]
        if is_horiz:
            ax.barh(indices + offset, s_vals, height=bar_w * 0.92, label=s["name"], color=col)
        else:
            ax.bar(indices + offset, s_vals, width=bar_w * 0.92, label=s["name"], color=col)

    if is_horiz:
        ax.set_yticks(indices)
        ax.set_yticklabels(all_cats)
        ax.invert_yaxis()
        ax.set_xlabel(y_label, color=text_color, fontsize=10, fontweight="600")
        ax.set_ylabel(x_label, color=text_color, fontsize=10, fontweight="600")
        _format_value_axis(ax.xaxis)
        if req.show_grid:
            ax.grid(True, axis="x", linestyle="--", alpha=0.6, color=grid_color)
    else:
        ax.set_xticks(indices)
        ax.set_xticklabels(all_cats, rotation=req.rotation)
        ax.set_xlabel(x_label, color=text_color, fontsize=10, fontweight="600")
        ax.set_ylabel(y_label, color=text_color, fontsize=10, fontweight="600")
        _format_value_axis(ax.yaxis)
        if req.show_grid:
            ax.grid(True, axis="y", linestyle="--", alpha=0.6, color=grid_color)

    ax.legend(framealpha=0.85, fontsize=8)


def render_unified_chart_png(chart_payload: dict, req: ChartRenderRequest) -> str:
    """
    Renderuje statyczny wykres PNG (base64) w Matplotlib dla wszystkich typów:
    bar, line, scatter, pie, heatmap oraz box.
    """
    chart_type = (req.chart_type or "bar").lower()
    cats = chart_payload.get("x") or []
    vals = chart_payload.get("y") or []
    series = chart_payload.get("series")
    sizes = chart_payload.get("sizes")
    counts = chart_payload.get("counts")
    heatmap = chart_payload.get("heatmap")

    if chart_type == "heatmap":
        if not heatmap or not heatmap.get("z"):
            raise InvalidRequestError("Brak danych macierzy 2D do wyrenderowania mapy ciepła.")
    elif len(cats) == 0 and not series:
        raise InvalidRequestError("Brak danych po agregacji do wyrenderowania wykresu.")

    agg_name = AGGREGATION_LABELS.get(req.aggregation, "Wartość")
    eff_group = req.group_col if (req.group_col and req.group_col != req.x_col) else None
    default_title = (
        f"{req.y_col} wg {req.x_col}"
        if chart_type in ("scatter", "box")
        else f"{agg_name} {req.y_col} wg {req.x_col}"
    )
    if eff_group:
        default_title += f" • {eff_group}"
    title = _label_or_default(req.title, default_title)
    x_label = _label_or_default(req.x_label, req.x_col)
    default_y_label = (
        (heatmap.get("y_axis_label") or req.y_col)
        if (chart_type == "heatmap" and heatmap)
        else (req.y_col if chart_type in ("scatter", "box") else f"{agg_name} ({req.y_col})")
    )
    y_label = _label_or_default(req.y_label, default_y_label)
    series_count = len(series) if series else max(len(cats), 6)
    palette_cols = _resolve_palette_colors(req.palette, req.color, series_count)

    fig, ax = plt.subplots(figsize=(8.2, 5.0), dpi=120)
    try:
        text_color, grid_color = _apply_theme(fig, ax, req.theme)

        if chart_type == "bar":
            if series:
                _render_grouped_bars(
                    ax, series, req, palette_cols, text_color, grid_color, x_label, y_label
                )
            else:
                str_cats = [str(c) for c in cats]
                bar_req = BarChartRequest(
                    file_id=req.file_id,
                    x_col=req.x_col,
                    y_col=req.y_col,
                    aggregation=req.aggregation,
                    sort_order=req.sort_order,
                    limit=req.limit,
                    orientation=req.orientation,
                    color=req.color,
                    palette=req.palette,
                    title=title,
                    x_label=x_label,
                    y_label=y_label,
                    show_grid=req.show_grid,
                    show_values=req.show_values,
                    rotation=req.rotation,
                    theme=req.theme,
                    filters=req.filters,
                )
                return render_bar_png(str_cats, vals, bar_req, title, x_label, y_label)

        elif chart_type == "line":
            if series:
                all_numeric = all(_is_all_numeric(s["x"]) for s in series if s["x"])
                if all_numeric:
                    for idx, s in enumerate(series):
                        col = palette_cols[idx % len(palette_cols)]
                        pairs = [
                            (float(xv), float(yv)) for xv, yv in zip(s["x"], s["y"], strict=False)
                        ]
                        if req.sort_order in ("none", "alpha"):
                            pairs.sort(key=lambda p: p[0])
                        sx = [p[0] for p in pairs]
                        sy = [p[1] for p in pairs]
                        few = len(sx) <= 40
                        ax.plot(
                            sx,
                            sy,
                            marker="o" if few else "",
                            markersize=4 if few else 0,
                            linewidth=2.2,
                            color=col,
                            label=s["name"],
                        )
                    _format_value_axis(ax.xaxis)
                else:
                    all_x: list[str] = []
                    seen_x: set[str] = set()
                    for cx in cats:
                        sc = str(cx)
                        if sc not in seen_x:
                            seen_x.add(sc)
                            all_x.append(sc)
                    for s in series:
                        for cx in s["x"]:
                            sc = str(cx)
                            if sc not in seen_x:
                                seen_x.add(sc)
                                all_x.append(sc)
                    if req.sort_order in ("none", "alpha"):
                        all_x.sort()
                    x_index = {label: i for i, label in enumerate(all_x)}
                    for idx, s in enumerate(series):
                        col = palette_cols[idx % len(palette_cols)]
                        pts = sorted(
                            (
                                (x_index[str(xv)], float(yv))
                                for xv, yv in zip(s["x"], s["y"], strict=False)
                                if str(xv) in x_index
                            ),
                            key=lambda p: p[0],
                        )
                        sx = [p[0] for p in pts]
                        sy = [p[1] for p in pts]
                        few = len(sx) <= 40
                        ax.plot(
                            sx,
                            sy,
                            marker="o" if few else "",
                            markersize=4 if few else 0,
                            linewidth=2.2,
                            color=col,
                            label=s["name"],
                        )
                    ax.set_xticks(range(len(all_x)))
                    ax.set_xticklabels(all_x)
                    if len(all_x) > MAX_LINE_X_LABELS:
                        ax.xaxis.set_major_locator(MaxNLocator(MAX_LINE_X_LABELS))
                ax.legend(framealpha=0.85, fontsize=8)
            else:
                line_color = (
                    palette_cols[0] if (req.palette and req.palette != "custom") else req.color
                )
                is_num_x = _is_all_numeric(cats)
                sx = [float(v) for v in cats] if is_num_x else [str(v) for v in cats]
                few = len(sx) <= 50
                ax.plot(
                    sx,
                    vals,
                    marker="o" if few else "",
                    markersize=5 if few else 0,
                    linewidth=2.4,
                    color=line_color,
                )
                if req.show_values and len(sx) <= 20:
                    for cx, cy in zip(sx, vals, strict=False):
                        ax.annotate(
                            format_number(float(cy)),
                            (cx, cy),
                            textcoords="offset points",
                            xytext=(0, 6),
                            ha="center",
                            fontsize=7.5,
                            color=text_color,
                        )
                if is_num_x:
                    if all(float(v).is_integer() for v in sx) and len(sx) <= 15:
                        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
                    _format_value_axis(ax.xaxis)
                elif len(cats) > MAX_LINE_X_LABELS:
                    ax.xaxis.set_major_locator(MaxNLocator(MAX_LINE_X_LABELS))
            ax.set_xlabel(x_label, color=text_color, fontsize=10, fontweight="600")
            ax.set_ylabel(y_label, color=text_color, fontsize=10, fontweight="600")
            ax.tick_params(axis="x", rotation=req.rotation)
            _format_value_axis(ax.yaxis)
            if req.show_grid:
                ax.grid(True, linestyle="--", alpha=0.6, color=grid_color)

        elif chart_type == "scatter":
            if series:
                for idx, s in enumerate(series):
                    col = palette_cols[idx % len(palette_cols)]
                    sx = [float(v) if isinstance(v, (int, float)) else idx for v in s["x"]]
                    sy = s["y"]
                    ss = _scale_marker_areas(s.get("sizes"), 45.0)
                    if len(sx) > MAX_STATIC_SCATTER_POINTS:
                        step = max(1, len(sx) // MAX_STATIC_SCATTER_POINTS)
                        sx, sy = sx[::step], sy[::step]
                        if isinstance(ss, list):
                            ss = ss[::step]
                    ax.scatter(
                        sx, sy, s=ss, color=col, alpha=0.78, edgecolors="none", label=s["name"]
                    )
                ax.legend(framealpha=0.85, fontsize=8)
            elif counts and chart_payload.get("meta", {}).get("binning", {}).get("binned"):
                cmap_name = "coolwarm" if req.palette == "coolwarm" else "viridis"
                sc = ax.scatter(cats, vals, c=counts, cmap=cmap_name, s=36, alpha=0.9)
                cbar = fig.colorbar(sc, ax=ax)
                cbar.set_label("Gęstość punktów", color=text_color, fontsize=9)
                cbar.ax.yaxis.set_tick_params(color=text_color)
                plt.setp(plt.getp(cbar.ax.axes, "yticklabels"), color=text_color, fontsize=8)
            else:
                sx = [float(v) if isinstance(v, (int, float)) else i for i, v in enumerate(cats)]
                sy = vals
                ss = _scale_marker_areas(sizes, 48.0)
                if len(sx) > MAX_STATIC_SCATTER_POINTS:
                    step = max(1, len(sx) // MAX_STATIC_SCATTER_POINTS)
                    sx, sy = sx[::step], sy[::step]
                    if isinstance(ss, list):
                        ss = ss[::step]
                ax.scatter(sx, sy, s=ss, color=req.color, alpha=0.78, edgecolors="none")

            ax.set_xlabel(x_label, color=text_color, fontsize=10, fontweight="600")
            ax.set_ylabel(y_label, color=text_color, fontsize=10, fontweight="600")
            _format_value_axis(ax.xaxis)
            _format_value_axis(ax.yaxis)
            if req.show_grid:
                ax.grid(True, linestyle="--", alpha=0.5, color=grid_color)

        elif chart_type == "pie":
            top_cats = [str(c) for c in cats[:10]]
            top_vals = [max(0.0, float(v)) for v in vals[:10]]
            if sum(top_vals) <= 0:
                raise InvalidRequestError("Wykres kołowy wymaga dodatnich wartości miary.")
            slice_colors = [palette_cols[i % len(palette_cols)] for i in range(len(top_cats))]
            for spine in ax.spines.values():
                spine.set_visible(False)
            wedges, texts, autotexts = ax.pie(
                top_vals,
                labels=top_cats,
                colors=slice_colors,
                autopct="%1.1f%%",
                startangle=140,
                textprops={"color": text_color, "fontsize": 9},
            )
            for at in autotexts:
                at.set_color("#ffffff" if req.theme == "dark" else "#0f172a")
                at.set_fontweight("bold")
            ax.axis("equal")

        elif chart_type == "heatmap":
            hx = heatmap["x"]
            hy = heatmap["y"]
            hz = np.asarray(heatmap["z"], dtype=np.float64)
            cmap_map = {
                "coolwarm": "RdBu_r",
                "plasma": "plasma",
                "vibrant": "plasma",
                "viridis": "viridis",
                "magma": "magma",
            }
            cmap_name = cmap_map.get(req.palette or "", "YlGnBu")
            im = ax.imshow(hz, aspect="auto", cmap=cmap_name, origin="lower")
            ax.set_xticks(np.arange(len(hx)))
            ax.set_xticklabels(hx, rotation=req.rotation)
            ax.set_yticks(np.arange(len(hy)))
            ax.set_yticklabels(hy)
            ax.set_xlabel(x_label, color=text_color, fontsize=10, fontweight="600")
            ax.set_ylabel(y_label, color=text_color, fontsize=10, fontweight="600")

            cbar = fig.colorbar(im, ax=ax)
            cbar.set_label(heatmap.get("value_label", "Wartość"), color=text_color, fontsize=9)
            cbar.ax.yaxis.set_tick_params(color=text_color)
            plt.setp(plt.getp(cbar.ax.axes, "yticklabels"), color=text_color, fontsize=8)

            if req.show_values and hz.size <= 144:
                mid = (float(np.max(hz)) + float(np.min(hz))) / 2.0
                for yi in range(hz.shape[0]):
                    for xi in range(hz.shape[1]):
                        cell_v = float(hz[yi, xi])
                        lbl_col = "#ffffff" if cell_v > mid else "#0f172a"
                        ax.text(
                            xi,
                            yi,
                            format_number(cell_v),
                            ha="center",
                            va="center",
                            fontsize=7.5,
                            color=lbl_col,
                        )

        elif chart_type == "box":
            is_horiz = req.orientation == "horizontal"
            grouped_buckets: dict[str, list[float]] = {}
            if series:
                for s in series:
                    for cx, cy in zip(s["x"], s["y"], strict=False):
                        grouped_buckets.setdefault(f"{cx} ({s['name']})", []).append(float(cy))
            else:
                for cx, cy in zip(cats, vals, strict=False):
                    grouped_buckets.setdefault(str(cx), []).append(float(cy))

            box_labels = list(grouped_buckets.keys())[:20]
            box_data = [grouped_buckets[k] for k in box_labels]
            if not box_data:
                raise InvalidRequestError("Brak danych liczbowych do wykresu pudełkowego.")

            bp = ax.boxplot(
                box_data,
                orientation="horizontal" if is_horiz else "vertical",
                patch_artist=True,
                tick_labels=box_labels,
                showmeans=req.show_values,
            )
            box_palette = _resolve_palette_colors(req.palette, req.color, len(box_data))
            fill_cols = (
                box_palette
                if (req.palette and req.palette != "custom") or series
                else [req.color for _ in box_data]
            )
            for patch, fc in zip(bp["boxes"], fill_cols, strict=False):
                patch.set_facecolor(fc)
                patch.set_alpha(0.75)
                patch.set_edgecolor(text_color)
            for median in bp["medians"]:
                median.set_color("#facc15" if req.theme == "dark" else "#0f172a")
                median.set_linewidth(2.0)

            if is_horiz:
                ax.set_xlabel(y_label, color=text_color, fontsize=10, fontweight="600")
                ax.set_ylabel(x_label, color=text_color, fontsize=10, fontweight="600")
                _format_value_axis(ax.xaxis)
                if req.show_grid:
                    ax.grid(True, axis="x", linestyle="--", alpha=0.6, color=grid_color)
            else:
                ax.set_xlabel(x_label, color=text_color, fontsize=10, fontweight="600")
                ax.set_ylabel(y_label, color=text_color, fontsize=10, fontweight="600")
                ax.tick_params(axis="x", rotation=req.rotation)
                _format_value_axis(ax.yaxis)
                if req.show_grid:
                    ax.grid(True, axis="y", linestyle="--", alpha=0.6, color=grid_color)

        else:
            raise InvalidRequestError(f"Nieobsługiwany typ wykresu statycznego: '{chart_type}'.")

        ax.set_title(title, color=text_color, fontsize=12, fontweight="bold", pad=14)
        plt.tight_layout()
        return _figure_to_base64(dpi=120)
    finally:
        plt.close(fig)
