"""
Wykresy PNG (base64) do wyników analiz. Figury powstają bez pyplot, który trzyma stan
globalny i nie jest bezpieczny przy równoległych żądaniach.
"""

import base64
import io

import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

from app.services.formatting import format_number

COLORS = [
    "#0d9488",
    "#f59e0b",
    "#6366f1",
    "#ec4899",
    "#84cc16",
    "#0ea5e9",
    "#ef4444",
    "#a855f7",
    "#78716c",
    "#14532d",
]
GRID = {"linestyle": "--", "alpha": 0.4}
MAX_LABEL_LENGTH = 24

_number_axis = FuncFormatter(lambda value, _pos: format_number(float(value)))


def _to_base64(fig: Figure) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=120)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _short(label: str) -> str:
    # "$" w matplotlib rozpoczyna wzór matematyczny
    text = label if len(label) <= MAX_LABEL_LENGTH else f"{label[: MAX_LABEL_LENGTH - 1]}…"
    return text.replace("$", r"\$")


def correlation_heatmap(columns: list[str], matrix: list[list[float | None]]) -> str:
    n = len(columns)
    side = max(4.0, min(9.0, 1.8 + 0.62 * n))
    fig = Figure(figsize=(side + 0.8, side), layout="constrained")
    ax = fig.subplots()
    values = np.array([[np.nan if v is None else v for v in row] for row in matrix], dtype=float)
    image = ax.imshow(values, cmap="RdBu_r", vmin=-1, vmax=1)
    labels = [_short(c) for c in columns]
    ax.set_xticks(range(n), labels, rotation=45, ha="right")
    ax.set_yticks(range(n), labels)
    if n <= 12:
        for i in range(n):
            for j in range(n):
                value = matrix[i][j]
                ax.text(
                    j,
                    i,
                    format_number(value, 2),
                    ha="center",
                    va="center",
                    fontsize=8,
                    color="white" if value is not None and abs(value) > 0.6 else "#0f172a",
                )
    fig.colorbar(image, ax=ax, shrink=0.8).ax.yaxis.set_major_formatter(_number_axis)
    return _to_base64(fig)


def box_plot(samples: list[np.ndarray], labels: list[str], y_label: str) -> str:
    fig = Figure(figsize=(6, 4), layout="constrained")
    ax = fig.subplots()
    boxes = ax.boxplot(
        samples,
        tick_labels=[_short(label) for label in labels],
        patch_artist=True,
        showmeans=True,
        widths=0.5,
        medianprops={"color": "#0f172a"},
        meanprops={"marker": "D", "markerfacecolor": "white", "markeredgecolor": "#0f172a"},
        flierprops={"markersize": 3, "alpha": 0.4},
    )
    for box, color in zip(boxes["boxes"], COLORS, strict=False):
        box.set_facecolor(color)
        box.set_alpha(0.7)
    ax.set_ylabel(_short(y_label))
    ax.yaxis.set_major_formatter(_number_axis)
    ax.grid(True, axis="y", **GRID)
    return _to_base64(fig)


def share_bars(
    counts: np.ndarray, row_labels: list[str], col_labels: list[str], row_title: str, col_title: str
) -> str:
    """Struktura procentowa kategorii `col_title` w każdej kategorii `row_title`."""
    shares = counts / counts.sum(axis=1, keepdims=True) * 100
    fig = Figure(figsize=(7, max(2.6, 1.4 + 0.36 * len(row_labels))), layout="constrained")
    ax = fig.subplots()
    names = [_short(label) for label in row_labels]
    left = np.zeros(len(names))
    for j, label in enumerate(col_labels):
        ax.barh(range(len(names)), shares[:, j], left=left, color=COLORS[j], label=_short(label))
        left += shares[:, j]
    ax.set_yticks(range(len(names)), names)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Udział (%)")
    ax.set_ylabel(_short(row_title))
    fig.legend(title=_short(col_title), loc="outside right upper", fontsize=8)
    return _to_base64(fig)


def outlier_share_bars(columns: list[str], percents: list[float]) -> str:
    fig = Figure(figsize=(6.5, max(2.2, 1.2 + 0.34 * len(columns))), layout="constrained")
    ax = fig.subplots()
    bars = ax.barh(range(len(columns)), percents, color=COLORS[0], height=0.6)
    ax.bar_label(bars, [f"{format_number(float(p), 2)}%" for p in percents], padding=3, fontsize=8)
    ax.set_yticks(range(len(columns)), [_short(c) for c in columns])
    ax.invert_yaxis()
    ax.set_xlim(0, max(max(percents) * 1.18, 1))
    ax.set_xlabel("Wartości odstające (%)")
    ax.xaxis.set_major_formatter(_number_axis)
    ax.grid(True, axis="x", **GRID)
    ax.set_axisbelow(True)
    return _to_base64(fig)


def cluster_plots(
    points: np.ndarray,
    labels: np.ndarray,
    axis_labels: tuple[str, str],
    sweep: list[dict],
    chosen_k: int,
) -> str:
    """Punkty pokolorowane klastrami oraz wykresy pomocne w doborze k: łokieć i silhouette."""
    fig = Figure(figsize=(9, 4.2), layout="constrained")
    grid = fig.add_gridspec(2, 2, width_ratios=[1.6, 1])
    scatter = fig.add_subplot(grid[:, 0])
    for cluster in range(chosen_k):
        mask = labels == cluster
        scatter.scatter(
            points[mask, 0],
            points[mask, 1],
            s=12,
            alpha=0.6,
            color=COLORS[cluster],
            label=f"Klaster {cluster + 1}",
        )
    scatter.set_xlabel(_short(axis_labels[0]))
    scatter.set_ylabel(_short(axis_labels[1]))
    scatter.xaxis.set_major_formatter(_number_axis)
    scatter.yaxis.set_major_formatter(_number_axis)
    scatter.grid(True, **GRID)
    scatter.legend(fontsize=8)

    ks = [row["k"] for row in sweep]
    for position, key, title in ((0, "inertia", "Metoda łokcia"), (1, "silhouette", "Silhouette")):
        ax = fig.add_subplot(grid[position, 1])
        ax.plot(ks, [row[key] for row in sweep], marker="o", markersize=4, color=COLORS[2])
        ax.axvline(chosen_k, color=COLORS[1], linestyle="--", linewidth=1.5)
        ax.set_title(title, fontsize=9)
        ax.set_xticks(ks)
        ax.tick_params(labelsize=8)
        ax.yaxis.set_major_formatter(_number_axis)
        ax.grid(True, **GRID)
    ax.set_xlabel("Liczba klastrów k", fontsize=8)
    return _to_base64(fig)


def pca_plots(
    scores: np.ndarray, loadings: np.ndarray, columns: list[str], shares: np.ndarray
) -> str:
    """Wiersze i kolumny w układzie dwóch pierwszych składowych oraz wykres osypiska."""
    fig = Figure(figsize=(9, 4.4), layout="constrained")
    biplot, scree = fig.subplots(1, 2, width_ratios=[1.4, 1])
    biplot.scatter(scores[:, 0], scores[:, 1], s=10, alpha=0.35, color=COLORS[0])
    # Ładunki są z zakresu od -1 do 1, więc strzałki są rozciągane do rozrzutu punktów
    stretch = 0.85 * max(float(np.abs(scores).max()), 1e-12)
    stretch /= max(float(np.hypot(loadings[:, 0], loadings[:, 1]).max()), 1e-12)
    tips = loadings * stretch
    for x, y in tips:
        biplot.annotate(
            "", xy=(x, y), xytext=(0, 0), arrowprops={"arrowstyle": "->", "color": COLORS[6]}
        )
    # Podpisy strzałek o podobnym kierunku nachodziłyby na siebie, więc są rozsuwane w pionie
    gap = 0.14 * stretch
    for side, align in ((tips[:, 0] >= 0, "left"), (tips[:, 0] < 0, "right")):
        previous = -np.inf
        for i in sorted(np.flatnonzero(side), key=lambda i: tips[i, 1]):
            x, y = tips[i]
            previous = max(float(y), previous + gap)
            biplot.text(x, previous, _short(columns[i]), fontsize=8, color="#0f172a", ha=align)
            # Podpis ma ok. 0,06 rozciągnięcia na znak i musi zmieścić się w osiach
            width = 0.045 * stretch * len(_short(columns[i]))
            biplot.update_datalim([(x + (width if align == "left" else -width), previous + gap)])
    biplot.update_datalim(tips)
    biplot.autoscale_view()
    biplot.set_xlabel("Składowa główna 1")
    biplot.set_ylabel("Składowa główna 2")
    biplot.xaxis.set_major_formatter(_number_axis)
    biplot.yaxis.set_major_formatter(_number_axis)
    biplot.grid(True, **GRID)

    numbers = range(1, len(shares) + 1)
    scree.bar(numbers, shares * 100, color=COLORS[2], label="udział")
    scree.plot(
        numbers,
        np.cumsum(shares) * 100,
        marker="o",
        markersize=4,
        color=COLORS[1],
        label="skumulowany",
    )
    scree.set_xlabel("Składowa główna")
    scree.set_ylabel("Wyjaśniona zmienność (%)")
    scree.set_ylim(0, 105)
    scree.xaxis.set_major_locator(MaxNLocator(integer=True))
    scree.yaxis.set_major_formatter(_number_axis)
    scree.grid(True, axis="y", **GRID)
    scree.set_axisbelow(True)
    scree.legend(fontsize=8)
    return _to_base64(fig)
