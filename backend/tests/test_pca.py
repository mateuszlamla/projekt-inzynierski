import json

import numpy as np
import polars as pl
import pytest

from app.exceptions import InvalidRequestError
from app.schemas.reports import AiDescriptionRequest, ReportRequest
from app.services.analysis import pca as pca_module
from app.services.analysis.pca import pca
from app.services.reports.builder import SECTION_BUILDERS, build_report
from app.services.reports.renderer import render_report_html


def correlated(n=300) -> pl.DataFrame:
    """a i b zmieniają się razem (w różnych skalach), c jest niezależna."""
    rng = np.random.default_rng(0)
    base = rng.normal(0, 1, n)
    return pl.DataFrame(
        {"a": base, "b": 100 * base + rng.normal(0, 5, n), "c": rng.normal(0, 1, n)}
    )


def test_matches_eigen_decomposition_of_correlation_matrix():
    frame = correlated()

    result = pca(frame.lazy())

    expected = np.linalg.eigvalsh(np.corrcoef(frame.to_numpy(), rowvar=False))[::-1]
    assert result["explained_variance"] == pytest.approx(expected.tolist())
    assert sum(result["explained_ratio"]) == pytest.approx(1)
    assert result["auto_components"] and result["components"] == 2
    assert result["loadings"]["a"][0] == pytest.approx(1, abs=0.02)
    assert result["loadings"]["b"][0] == pytest.approx(1, abs=0.02)
    assert abs(result["loadings"]["c"][1]) == pytest.approx(1, abs=0.02)
    assert "z kolumnami" in result["interpretation"]
    json.dumps(result, allow_nan=False)


def test_loadings_are_correlations_also_without_standardization():
    frame = correlated()

    result = pca(frame.lazy(), standardize=False, components=1)

    assert result["explained_ratio"][0] > 0.99
    assert result["loadings"]["b"] == pytest.approx([1], abs=0.001)
    assert result["loadings"]["a"][0] > 0.99
    assert "Bez standaryzacji" in result["warnings"][0]


def test_missing_values_constant_column_and_batches(monkeypatch):
    frame = correlated().with_columns(pl.lit(0.1).alias("stala"))
    broken = pl.DataFrame(
        {"a": [None, float("nan")], "b": [1.0, 1.0], "c": [1.0, 1.0], "stala": [0.1, 0.1]}
    )
    full = pca(frame.lazy())
    monkeypatch.setattr(pca_module, "BATCH_ROWS", 70)
    monkeypatch.setattr(pca_module, "PLOT_SAMPLE", 50)

    result = pca(pl.concat([frame, broken]).lazy())

    assert result["columns"] == ["a", "b", "c"]
    assert (result["samples_count"], result["skipped_rows"]) == (300, 2)
    assert result["explained_variance"] == pytest.approx(full["explained_variance"])
    assert "stala" in result["warnings"][1]


def test_invalid_input():
    lf = correlated().with_columns(pl.lit(1).alias("stala"), pl.lit("x").alias("nazwa")).lazy()

    with pytest.raises(InvalidRequestError, match="co najmniej dwie kolumny liczbowe"):
        pca(lf, ["a", "a"])
    with pytest.raises(InvalidRequestError, match="wymaga kolumn liczbowych"):
        pca(lf, ["a", "nazwa"])
    with pytest.raises(InvalidRequestError, match="zmiennych wartościach"):
        pca(lf, ["a", "stala"])
    with pytest.raises(InvalidRequestError, match="najwyżej 2"):
        pca(lf, ["a", "b"], components=3)


def test_endpoint(client, upload):
    upload(correlated().write_csv().encode(), "p.csv")
    url = "/analysis/pca"

    assert client.post(url, json={"file_id": "p.csv"}).json()["components"] == 2
    assert client.post(url, json={"file_id": "p.csv", "components": 0}).status_code == 422


def test_report_section_and_facts(client, upload, registry):
    upload(correlated().write_csv().encode(), "p.csv")
    section = {"type": "pca", "request": {"file_id": "p.csv"}}

    req = ReportRequest.model_validate({"title": "R", "sections": [section]})
    html = render_report_html(build_report(req, registry))
    parsed = AiDescriptionRequest.model_validate({"section": section}).section
    facts = SECTION_BUILDERS["pca"](parsed, registry)["facts"]

    assert "Analiza głównych składowych (PCA)" in html
    assert "Ładunki (korelacje kolumn ze składowymi)" in html
    assert facts["tabele"][1]["wiersze"][0]["Kolumna"] == "a"
