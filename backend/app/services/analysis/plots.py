"""
Wykresy PNG (base64) do wyników analiz. Figury powstają bez pyplot, który trzyma stan
globalny i nie jest bezpieczny przy równoległych żądaniach.
"""

import base64
import io

import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter

from app.services.formatting import format_number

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
