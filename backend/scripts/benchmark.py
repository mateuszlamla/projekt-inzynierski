"""
Benchmark operacji na danych: silnik aplikacji (Polars) kontra pandas.

Każdy pomiar działa w osobnym procesie, więc szczytowe zużycie pamięci jednej
operacji nie zawyża kolejnej. Uruchomienie z katalogu backend/:

    pip install -r requirements-bench.txt
    python scripts/benchmark.py
"""

import argparse
import csv
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENGINES = ("polars", "pandas")
OPERATIONS = {
    "import": "Import CSV do Parquet",
    "filter": "Filtr a > 500 z zapisem",
    "fill_null": "Uzupełnienie braków średnią",
    "drop_duplicates": "Usunięcie duplikatów",
    "join": "Złączenie ze słownikiem",
    "aggregate": "Grupowanie: suma i średnia",
    "preview": "Podgląd 200 wierszy ze środka",
}
DEFAULT_SIZES = (100_000, 1_000_000, 10_000_000)


def peak_memory_mb() -> float:
    """Szczytowa pamięć tego procesu."""
    try:
        # Linux: VmHWM zeruje się przy exec, w przeciwieństwie do ru_maxrss
        with open("/proc/self/status") as status:
            line = next(line for line in status if line.startswith("VmHWM"))
        return int(line.split()[1]) / 1024
    except FileNotFoundError:
        import psutil  # Windows

        return psutil.Process().memory_info().peak_wset / 1024**2


def generate(rows: int, data_dir: Path):
    """Dane syntetyczne: te same dla obu silników i przy każdym uruchomieniu."""
    import polars as pl

    i = pl.col("id")
    pl.select(pl.int_range(0, rows).alias("id")).lazy().select(
        i,
        pl.format("region_{}", i % 7).alias("region"),
        (i * 7919 % 1000).alias("a"),
        # Co dwudziesta wartość jest pusta
        pl.when(i % 20 != 0).then((i * 104729 % 9973) / 10).alias("b"),
        pl.format("kategoria_{}", i % 13).alias("c"),
    ).sink_csv(data_dir / "data.csv")
    pl.scan_csv(data_dir / "data.csv").sink_parquet(data_dir / "data.parquet")
    pl.DataFrame(
        {"region": [f"region_{n}" for n in range(7)], "waga": list(range(7))}
    ).write_parquet(data_dir / "regions.parquet")


def run_polars(operation: str, data_dir: Path, out: Path) -> list:
    """
    Te same funkcje, których używa aplikacja. Zwraca czas i funkcję liczącą
    wartości kontrolne, wywoływaną dopiero po odczycie pamięci.
    """
    sys.path.insert(0, str(BACKEND_DIR))
    import polars as pl

    from app.services.datasets.importers import CsvOptions, convert_to_parquet
    from app.services.datasets.steps import apply_join, apply_step

    began = time.perf_counter()
    source = pl.scan_parquet(data_dir / "data.parquet")
    steps = {
        "filter": {"type": "filter", "params": {"column": "a", "operator": "gt", "value": 500}},
        "fill_null": {"type": "fill_null", "params": {"column": "b", "strategy": "mean"}},
        "drop_duplicates": {"type": "drop_duplicates", "params": {"columns": ["region", "a"]}},
    }
    if operation == "import":
        convert_to_parquet("csv", str(data_dir / "data.csv"), str(out), CsvOptions())
    elif operation in steps:
        apply_step(source, steps[operation]).sink_parquet(out)
    elif operation == "join":
        regions = pl.scan_parquet(data_dir / "regions.parquet")
        params = {"how": "left", "left_on": "region", "right_on": "region"}
        apply_join(source, regions, params).sink_parquet(out)
    elif operation == "aggregate":
        result = (
            source.group_by("region")
            .agg(pl.col("a").sum().alias("suma"), pl.col("b").mean().alias("srednia"))
            .collect()
        )
        seconds = time.perf_counter() - began
        return seconds, lambda: [
            result.height,
            result["suma"].sum(),
            round(result["srednia"].sum(), 3),
        ]
    else:
        middle = source.select(pl.len()).collect().item() // 2
        page = source.slice(middle, 200).collect()
        seconds = time.perf_counter() - began
        return seconds, lambda: [page.height, page["id"].sum()]

    seconds = time.perf_counter() - began

    def check():
        totals = pl.scan_parquet(out).select(pl.len(), pl.col("id").sum(), pl.col("b").sum())
        rows, ids, b = totals.collect().row(0)
        return [rows, ids, round(b, 1)]

    return seconds, check


def run_pandas(operation: str, data_dir: Path, out: Path) -> list:
    import pandas as pd

    began = time.perf_counter()
    if operation == "import":
        pd.read_csv(data_dir / "data.csv").to_parquet(out, index=False)
    elif operation == "aggregate":
        frame = pd.read_parquet(data_dir / "data.parquet", columns=["region", "a", "b"])
        result = frame.groupby("region").agg(suma=("a", "sum"), srednia=("b", "mean"))
        seconds = time.perf_counter() - began
        return seconds, lambda: [
            len(result),
            int(result["suma"].sum()),
            round(float(result["srednia"].sum()), 3),
        ]
    else:
        frame = pd.read_parquet(data_dir / "data.parquet")
        if operation == "preview":
            page = frame.iloc[len(frame) // 2 : len(frame) // 2 + 200]
            seconds = time.perf_counter() - began
            return seconds, lambda: [len(page), int(page["id"].sum())]
        if operation == "filter":
            frame = frame[frame["a"] > 500]
        elif operation == "fill_null":
            frame["b"] = frame["b"].fillna(frame["b"].mean())
        elif operation == "drop_duplicates":
            frame = frame.drop_duplicates(subset=["region", "a"], keep="first")
        else:
            regions = pd.read_parquet(data_dir / "regions.parquet")
            frame = frame.merge(regions, on="region", how="left")
        frame.to_parquet(out, index=False)

    seconds = time.perf_counter() - began

    def check():
        result = pd.read_parquet(out, columns=["id", "b"])
        return [len(result), int(result["id"].sum()), round(float(result["b"].sum()), 1)]

    return seconds, check


def run_child(engine: str, operation: str, data_dir: Path):
    out = data_dir / f"out-{engine}.parquet"
    runner = run_polars if engine == "polars" else run_pandas
    seconds, check = runner(operation, data_dir, out)
    # Pamięć przed kontrolą wyniku, żeby odczyt kontrolny jej nie zawyżał
    peak = peak_memory_mb()
    print(json.dumps({"seconds": seconds, "peak_mb": peak, "check": check()}))


def spawn(*args) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, __file__, *map(str, args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def measure(engine: str, operation: str, data_dir: Path, repeats: int) -> dict:
    runs = []
    for _ in range(repeats):
        process = spawn("--child", engine, operation, data_dir)
        if process.returncode != 0:
            # -9: system zabił proces, zwykle z braku pamięci
            killed = process.returncode == -9 or "MemoryError" in process.stderr
            error = "brak pamięci" if killed else process.stderr.strip().splitlines()[-1]
            return {"seconds": None, "peak_mb": None, "check": None, "error": error}
        runs.append(json.loads(process.stdout.strip().splitlines()[-1]))
    return {
        "seconds": statistics.median(run["seconds"] for run in runs),
        "peak_mb": max(run["peak_mb"] for run in runs),
        "check": runs[0]["check"],
        "error": "",
    }


def environment() -> str:
    from importlib.metadata import version

    try:
        with open("/proc/meminfo") as meminfo:
            ram = f", RAM {int(meminfo.readline().split()[1]) / 1024**2:.0f} GB"
    except FileNotFoundError:
        ram = ""
    libraries = ", ".join(f"{name} {version(name)}" for name in ("polars", "pandas", "pyarrow"))
    return (
        f"{platform.system()} {platform.machine()}, {os.cpu_count()} wątków{ram}; "
        f"Python {platform.python_version()}, {libraries}"
    )


def to_markdown(results: list[dict], repeats: int) -> str:
    def cell(value, digits):
        return "—" if value is None else f"{value:.{digits}f}".replace(".", ",")

    lines = [
        "# Benchmark: Polars (silnik aplikacji) i pandas",
        "",
        f"Środowisko: {environment()}.",
        "",
        f"Czas to mediana z {repeats} powtórzeń, pamięć to najwyższy szczyt całego procesu "
        "(razem z interpreterem i bibliotekami). Każdy pomiar w osobnym procesie.",
        "Polars działa przez funkcje aplikacji (import obejmuje wykrywanie kodowania, "
        "separatora i ostrzeżenia), pandas z domyślnymi ustawieniami.",
    ]
    for rows in dict.fromkeys(r["rows"] for r in results):
        lines += [
            "",
            f"## {rows:,} wierszy".replace(",", " "),
            "",
            "| Operacja | Polars [s] | pandas [s] | Polars [MB] | pandas [MB] |",
            "|---|---:|---:|---:|---:|",
        ]
        by_key = {(r["operation"], r["engine"]): r for r in results if r["rows"] == rows}
        for operation, label in OPERATIONS.items():
            a, b = by_key[operation, "polars"], by_key[operation, "pandas"]
            lines.append(
                f"| {label} | {cell(a['seconds'], 3)} | {cell(b['seconds'], 3)} "
                f"| {cell(a['peak_mb'], 0)} | {cell(b['peak_mb'], 0)} |"
            )
    problems = [r for r in results if r["error"]]
    if problems:
        lines += ["", "## Nieudane pomiary", ""]
        lines += [f"- {r['rows']}, {r['operation']}, {r['engine']}: {r['error']}" for r in problems]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--sizes", type=int, nargs="+", default=DEFAULT_SIZES)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--out", type=Path, default=BACKEND_DIR / "scripts" / "results")
    args = parser.parse_args(argv)

    results, mismatches = [], []
    for rows in args.sizes:
        with tempfile.TemporaryDirectory() as temp:
            data_dir = Path(temp)
            generated = spawn("--generate", rows, data_dir)
            if generated.returncode != 0:
                raise RuntimeError(generated.stderr)
            for operation in OPERATIONS:
                checks = []
                for engine in ENGINES:
                    result = measure(engine, operation, data_dir, args.repeats)
                    checks.append(result.pop("check"))
                    results.append(
                        {"rows": rows, "operation": operation, "engine": engine, **result}
                    )
                    print(rows, operation, engine, result, flush=True)
                # Porównanie ma sens tylko, gdy oba silniki dały ten sam wynik
                if all(checks) and checks[0] != checks[1]:
                    mismatches.append(f"{rows} {operation}: {checks[0]} != {checks[1]}")

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "benchmark.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    (args.out / "benchmark.md").write_text(to_markdown(results, args.repeats), encoding="utf-8")

    for mismatch in mismatches:
        print("RÓŻNE WYNIKI:", mismatch)
    return 1 if mismatches else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        run_child(sys.argv[2], sys.argv[3], Path(sys.argv[4]))
    elif sys.argv[1:2] == ["--generate"]:
        generate(int(sys.argv[2]), Path(sys.argv[3]))
    else:
        sys.exit(main())
