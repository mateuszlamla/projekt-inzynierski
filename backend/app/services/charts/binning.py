import time

import numpy as np
import polars as pl

DEFAULT_SCATTER_THRESHOLD = 10000
MAX_RAW_SCATTER_POINTS = 20000


def bin_2d(x: list, y: list, n_bins: int = 50, min_count: int = 1):
    """
    2D Binning

    :param x: x coordinates
    :param y: y coordinates
    :param n_bins: number of bins
    :param min_count: minimum count
    :return: binned data
    """

    start_time = time.perf_counter()

    if len(x) == 0:
        return (
            [],
            [],
            [],
            {
                "binned": False,
                "algorithm": "histogram2d",
                "points_count": 0,
                "original_points": 0,
                "execution_time_ms": 0.0,
            },
        )

    x_arr = np.asarray(x, dtype=np.float64)
    y_arr = np.asarray(y, dtype=np.float64)

    valid_mask = np.isfinite(x_arr) & np.isfinite(y_arr)

    x_arr = x_arr[valid_mask]
    y_arr = y_arr[valid_mask]

    if len(x_arr) == 0:
        return (
            [],
            [],
            [],
            {
                "binned": False,
                "algorithm": "histogram2d",
                "points_count": 0,
                "original_points": len(x),
                "execution_time_ms": 0.0,
            },
        )

    H, x_edges, y_edges = np.histogram2d(x_arr, y_arr, bins=n_bins)

    x_centers = (x_edges[:-1] + x_edges[1:]) / 2.0
    y_centers = (y_edges[:-1] + y_edges[1:]) / 2.0

    ix, iy = np.where(H >= min_count)

    sampled_x = x_centers[ix].tolist()
    sampled_y = y_centers[iy].tolist()
    counts = H[ix, iy].astype(int).tolist()

    duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

    meta_info = {
        "binned": True,
        "algorithm": "histogram2d",
        "n_bins": n_bins,
        "original_points": len(x),
        "points_count": len(sampled_x),
        "max_density": max(counts) if counts else 0,
        "execution_time_ms": duration_ms,
    }

    return (sampled_x, sampled_y, counts, meta_info)


def sample_lazy_uniform(lf: pl.LazyFrame, total_rows: int, target_rows: int) -> pl.LazyFrame:
    """
    Deterministyczne, równomierne próbkowanie strumieniowe w Polars LazyFrame (O(1) RAM).
    Używa 64-bitowego hasha indeksu wiersza, dzięki czemu nie wczytuje całego zbioru
    do pamięci nawet przy dziesiątkach milionów rekordów i nie faworyzuje początku pliku.
    """
    if total_rows <= target_rows or target_rows <= 0:
        return lf
    # Niewielki zapas (5%), aby po filtrze hasha i .limit(target_rows) zbliżyć się do limitu
    share = min(1.0, (target_rows * 1.05) / total_rows)
    cutoff = int(share * (2**64 - 1))
    cols = list(lf.collect_schema().names())
    return (
        lf.with_row_index("__sample_row_idx__")
        .filter(pl.col("__sample_row_idx__").hash(seed=0) <= pl.lit(cutoff, dtype=pl.UInt64))
        .select(cols)
        .limit(target_rows)
    )


def bin_2d_lazy(
    lf: pl.LazyFrame,
    x_col: str,
    y_col: str,
    n_bins: int = 50,
    min_count: int = 1,
    precomputed_bounds: dict | None = None,
) -> tuple[list[float], list[float], list[int], dict]:
    """
    Strumieniowy 2D Binning (histogram2d) wykonywany bezpośrednio w silniku Polars (Rust)
    z `engine="streaming"`, bez materializowania surowych kolumn jako list w Pythonie.
    Bezpieczny dla zbiorów rzędu 70+ mln wierszy.
    """
    start_time = time.perf_counter()
    n_bins = max(1, int(n_bins or 50))

    x_raw = pl.col(x_col).cast(pl.Float64, strict=False)
    y_raw = pl.col(y_col).cast(pl.Float64, strict=False)
    clean_lf = lf.select(
        pl.when(x_raw.is_finite()).then(x_raw).alias("__x__"),
        pl.when(y_raw.is_finite()).then(y_raw).alias("__y__"),
    ).drop_nulls()

    bounds = precomputed_bounds or (
        clean_lf.select(
            n=pl.len(),
            x_min=pl.col("__x__").min(),
            x_max=pl.col("__x__").max(),
            y_min=pl.col("__y__").min(),
            y_max=pl.col("__y__").max(),
        )
        .collect(engine="streaming")
        .row(0, named=True)
    )

    total_n = int(bounds["n"] or 0)
    if total_n == 0 or bounds["x_min"] is None or bounds["y_min"] is None:
        return (
            [],
            [],
            [],
            {
                "binned": False,
                "algorithm": "polars_histogram2d",
                "points_count": 0,
                "original_points": 0,
                "execution_time_ms": round((time.perf_counter() - start_time) * 1000, 2),
            },
        )

    x_min, x_max = float(bounds["x_min"]), float(bounds["x_max"])
    y_min, y_max = float(bounds["y_min"]), float(bounds["y_max"])

    if x_max == x_min and y_max == y_min:
        sampled_x = [x_min] if total_n >= min_count else []
        sampled_y = [y_min] if total_n >= min_count else []
        counts = [total_n] if total_n >= min_count else []
        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return (
            sampled_x,
            sampled_y,
            counts,
            {
                "binned": True,
                "algorithm": "polars_histogram2d",
                "n_bins": n_bins,
                "original_points": total_n,
                "points_count": len(sampled_x),
                "max_density": total_n if counts else 0,
                "execution_time_ms": duration_ms,
            },
        )

    if x_max > x_min:
        dx = (x_max - x_min) / n_bins
        bx_expr = ((pl.col("__x__") - x_min) / dx).floor().cast(pl.Int32).clip(0, n_bins - 1)
    else:
        dx = 0.0
        bx_expr = pl.lit(0, dtype=pl.Int32)

    if y_max > y_min:
        dy = (y_max - y_min) / n_bins
        by_expr = ((pl.col("__y__") - y_min) / dy).floor().cast(pl.Int32).clip(0, n_bins - 1)
    else:
        dy = 0.0
        by_expr = pl.lit(0, dtype=pl.Int32)

    binned_df = (
        clean_lf.select(bx_expr.alias("__bx__"), by_expr.alias("__by__"))
        .group_by(["__bx__", "__by__"])
        .agg(pl.len().alias("__cnt__"))
        .filter(pl.col("__cnt__") >= min_count)
        .sort(["__bx__", "__by__"])
        .collect(engine="streaming")
    )

    bx_vals = binned_df["__bx__"].to_list()
    by_vals = binned_df["__by__"].to_list()
    counts = [int(c) for c in binned_df["__cnt__"].to_list()]

    sampled_x = [x_min + (idx + 0.5) * dx if dx > 0 else x_min for idx in bx_vals]
    sampled_y = [y_min + (idx + 0.5) * dy if dy > 0 else y_min for idx in by_vals]

    duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
    meta_info = {
        "binned": True,
        "algorithm": "polars_histogram2d",
        "n_bins": n_bins,
        "original_points": total_n,
        "points_count": len(sampled_x),
        "max_density": max(counts) if counts else 0,
        "execution_time_ms": duration_ms,
    }
    return (sampled_x, sampled_y, counts, meta_info)
