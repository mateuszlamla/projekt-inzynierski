import json

import numpy as np
import polars as pl
import pytest

from app.exceptions import InvalidRequestError
from app.schemas.reports import AiDescriptionRequest, ReportRequest
from app.services.analysis import clustering
from app.services.analysis.clustering import kmeans
from app.services.reports.builder import SECTION_BUILDERS, build_report
from app.services.reports.renderer import render_report_html


def blobs(sizes=(60, 40, 20), extra=()) -> pl.DataFrame:
    """Trzy odległe od siebie grupy wokół (0, 0), (100, 0) i (0, 1)."""
    rng = np.random.default_rng(0)
    centers = [(0, 0), (100, 0), (0, 1)]
    points = np.vstack(
        [rng.normal(c, (1, 0.01), (n, 2)) for c, n in zip(centers, sizes, strict=True)]
    )
    frame = pl.DataFrame({"x": points[:, 0], "y": points[:, 1]})
    return frame.with_columns(extra)


def test_finds_known_clusters_and_chooses_k():
    result = kmeans(blobs().lazy())

    assert result["auto_k"] and result["k"] == 3
    # Klastry od najliczniejszego, centra w jednostkach danych
    assert [c["size"] for c in result["clusters"]] == [60, 40, 20]
    assert result["clusters"][1]["center"]["x"] == pytest.approx(100, abs=1)
    assert result["clusters"][2]["center"]["y"] == pytest.approx(1, abs=0.05)
    assert result["silhouette"] > 0.9
    assert "ma 3 klastry o liczebności od 20 do 60" in result["interpretation"]
    assert "silna" in result["interpretation"]
    assert [row["k"] for row in result["sweep"]] == list(range(2, 9))
    json.dumps(result, allow_nan=False)


def test_result_is_repeatable():
    first, second = kmeans(blobs().lazy()), kmeans(blobs().lazy())

    # Surowe liczby mogą różnić się ostatnią cyfrą, bo sklearn sumuje je w kilku wątkach
    assert first["tables"] == second["tables"]
    assert first["interpretation"] == second["interpretation"]


def test_manual_k():
    result = kmeans(blobs().lazy(), ["x", "y"], k=10)

    assert not result["auto_k"]
    assert len(result["clusters"]) == 10
    assert sum(c["size"] for c in result["clusters"]) == 120
    assert "Wybrany podział ma 10 klastrów" in result["interpretation"]


def test_standardization_changes_which_column_decides():
    # Bez standaryzacji mała kolumna y nie wpływa na podział na dwa klastry według x
    raw = kmeans(blobs().lazy(), k=2, standardize=False)

    assert [c["size"] for c in raw["clusters"]] == [80, 40]
    assert "Bez standaryzacji" in raw["warnings"][0]
    assert kmeans(blobs().lazy(), k=3)["clusters"][2]["size"] == 20


def test_missing_values_and_constant_column():
    frame = blobs(extra=[pl.lit(0.1).alias("stala")])
    broken = pl.DataFrame({"x": [None, float("nan")], "y": [1.0, 1.0], "stala": [0.1, 0.1]})

    result = kmeans(pl.concat([frame, broken]).lazy())

    assert (result["samples_count"], result["skipped_rows"], result["k"]) == (120, 2, 3)
    assert "Pominięte wiersze z brakami danych: 2." in result["warnings"]
    assert "stala" in result["warnings"][1]


def test_large_data_is_sampled_but_all_rows_are_assigned(monkeypatch):
    monkeypatch.setattr(clustering, "SWEEP_SAMPLE", 60)
    monkeypatch.setattr(clustering, "SILHOUETTE_SAMPLE", 40)
    monkeypatch.setattr(clustering, "PLOT_SAMPLE", 30)

    result = kmeans(blobs().lazy())

    assert [c["size"] for c in result["clusters"]] == [60, 40, 20]


def test_model_fitted_on_sample_matches_full_fit(monkeypatch):
    frame = blobs(sizes=(600, 400, 200), extra=[(pl.col("x") + pl.col("y")).alias("z")])
    full = kmeans(frame.lazy(), k=3)
    monkeypatch.setattr(clustering, "FIT_SAMPLE", 150)
    monkeypatch.setattr(clustering, "BATCH_ROWS", 70)

    result = kmeans(frame.lazy(), k=3)

    assert [c["size"] for c in result["clusters"]] == [600, 400, 200]
    for got, expected in zip(result["clusters"], full["clusters"], strict=True):
        assert got["center"] == pytest.approx(expected["center"])
    assert any("na losowej próbie 150 wierszy" in w for w in result["warnings"])
    assert not full["warnings"]


def test_too_few_distinct_rows():
    lf = pl.DataFrame({"a": [1, 1, 2], "b": [1, 1, 2]}).lazy()
    with pytest.raises(InvalidRequestError, match="Za mało różnych wierszy"):
        kmeans(lf)

    lf = pl.DataFrame({"a": [1, 2, 3, 4], "b": [1, 5, 2, 9]}).lazy()
    with pytest.raises(InvalidRequestError, match="najwyżej 3"):
        kmeans(lf, k=4)


def test_invalid_columns():
    lf = blobs(extra=[pl.lit("a").alias("nazwa"), pl.lit(None, pl.Float64).alias("puste")]).lazy()

    with pytest.raises(InvalidRequestError, match="co najmniej dwie"):
        kmeans(lf, ["x", "x"])
    with pytest.raises(InvalidRequestError, match="wymaga kolumn liczbowych"):
        kmeans(lf, ["x", "nazwa"])
    with pytest.raises(InvalidRequestError, match="Brak wierszy"):
        kmeans(lf, ["x", "puste"])


def test_endpoint(client, upload):
    upload(blobs().write_csv().encode(), "k.csv")
    url = "/analysis/kmeans"

    assert client.post(url, json={"file_id": "k.csv"}).json()["k"] == 3
    assert client.post(url, json={"file_id": "k.csv", "k": 1}).status_code == 422
    assert client.post(url, json={"file_id": "k.csv", "k": 11}).status_code == 422


def test_report_section_and_facts(client, upload, registry):
    upload(blobs().write_csv().encode(), "k.csv")
    section = {"type": "kmeans", "request": {"file_id": "k.csv"}}

    req = ReportRequest.model_validate({"title": "R", "sections": [section]})
    html = render_report_html(build_report(req, registry))
    parsed = AiDescriptionRequest.model_validate({"section": section}).section
    facts = SECTION_BUILDERS["kmeans"](parsed, registry)["facts"]

    assert "Klasteryzacja k-średnich" in html
    assert "Centra klastrów (średnie)" in html
    assert facts["tabele"][0]["wiersze"][0]["Klaster 1"] == "60"
