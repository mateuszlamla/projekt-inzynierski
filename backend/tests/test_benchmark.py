import csv

import pytest

from scripts import benchmark

pytest.importorskip("pyarrow")


def test_both_engines_agree_and_results_are_exported(tmp_path):
    # Kod wyjścia 1 oznacza, że Polars i pandas dały różne wyniki
    assert benchmark.main(["--sizes", "1000", "--repeats", "1", "--out", str(tmp_path)]) == 0

    with open(tmp_path / "benchmark.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(benchmark.OPERATIONS) * len(benchmark.ENGINES)
    assert not any(row["error"] for row in rows)
    assert "## 1 000 wierszy" in (tmp_path / "benchmark.md").read_text(encoding="utf-8")
