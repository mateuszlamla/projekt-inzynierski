import json

import numpy as np
import polars as pl
import pytest
from scipy import stats

from app.exceptions import InvalidRequestError, ServiceUnavailableError
from app.schemas.reports import AiDescriptionRequest, ReportRequest
from app.services.analysis import common, correlation
from app.services.analysis.correlation import MAX_COLUMNS, correlations, strength
from app.services.reports.builder import SECTION_BUILDERS, build_report
from app.services.reports.renderer import render_report_html

# Klasyczny przykład: y rośnie z x monotonicznie, ale nieliniowo; z maleje liniowo
FRAME = pl.DataFrame(
    {
        "x": [1, 2, 3, 4, 5, 6],
        "y": [1, 4, 9, 16, 25, 36],
        "z": [12.0, 10.0, 8.0, 6.0, 4.0, 2.0],
        "nazwa": list("abcdef"),
    }
)


def _pair(result, a, b):
    return next(p for p in result["pairs"] if {p["x"], p["y"]} == {a, b})


def test_pearson_known_values():
    result = correlations(FRAME.lazy())

    # Kolumna tekstowa jest pomijana, gdy użytkownik nie wskazał kolumn
    assert result["columns"] == ["x", "y", "z"]
    # sum((x-3.5)(y-91/6)) / sqrt(17.5 * SSy) policzone ręcznie
    assert _pair(result, "x", "y")["r"] == pytest.approx(122.5 / (17.5 * 5369 / 6) ** 0.5)
    assert _pair(result, "x", "z")["r"] == pytest.approx(-1.0)
    matrix = np.array(result["matrix"])
    assert np.allclose(matrix, matrix.T)
    assert np.allclose(np.diag(matrix), 1)


def test_spearman_measures_monotonic_relation():
    result = correlations(FRAME.lazy(), ["x", "y"], "spearman")

    assert _pair(result, "x", "y")["r"] == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("method", "func"), [("pearson", stats.pearsonr), ("spearman", stats.spearmanr)]
)
def test_missing_values_are_dropped_per_pair(method, func):
    rng = np.random.default_rng(1)
    a, b, c = rng.normal(size=(3, 50))
    b = b + a
    a[:5], c[10:20] = np.nan, np.nan
    result = correlations(pl.DataFrame({"a": a, "b": b, "c": c}).lazy(), None, method)

    pair = _pair(result, "a", "b")
    expected = func(a[5:], b[5:])
    assert pair["n"] == 45
    assert _pair(result, "a", "c")["n"] == 35
    assert pair["r"] == pytest.approx(expected.statistic)
    assert pair["p_value"] == pytest.approx(expected.pvalue)


def test_spearman_with_ties_matches_scipy_across_chunks(monkeypatch):
    monkeypatch.setattr(correlation, "RANK_CHUNK", 64)
    rng = np.random.default_rng(2)
    a = rng.integers(0, 10, 1000).astype(float)
    b = a + rng.integers(0, 10, 1000)

    pair = correlations(pl.DataFrame({"a": a, "b": b}).lazy(), None, "spearman")["pairs"][0]

    expected = stats.spearmanr(a, b)
    assert pair["r"] == pytest.approx(expected.statistic)
    assert pair["p_value"] == pytest.approx(expected.pvalue)


def test_constant_column_is_skipped_with_warning():
    lf = FRAME.with_columns(pl.lit(5).alias("stala")).lazy()

    result = correlations(lf, ["x", "y", "stala"])

    assert len(result["pairs"]) == 1
    assert result["matrix"][0][2] is None
    assert any("Pominięte pary" in w and "stala" in w for w in result["warnings"])
    json.dumps(result, allow_nan=False)


def test_interpretation_names_strongest_pair():
    result = correlations(FRAME.lazy())

    assert "łączy kolumny x i z: silna, ujemna (r = -1, p < 0,001)" in result["interpretation"]
    assert result["tables"][0]["rows"][0][0] == "x – z"


def test_strength_thresholds():
    assert [strength(r) for r in (0.05, -0.1, 0.3, -0.5)] == [
        "znikoma",
        "słaba",
        "umiarkowana",
        "silna",
    ]


@pytest.mark.parametrize(
    ("frame", "columns", "message"),
    [
        (FRAME, ["x", "nazwa"], "wymaga kolumn liczbowych: nazwa"),
        (FRAME, ["x"], "co najmniej dwóch"),
        (FRAME, ["x", "brak"], "nie istnieją"),
        (FRAME.head(2), ["x", "y"], "za mało wspólnych"),
        (pl.DataFrame({f"k{i}": [1, 2, 3] for i in range(MAX_COLUMNS + 1)}), None, "najwyżej"),
    ],
)
def test_invalid_input(frame, columns, message):
    with pytest.raises(InvalidRequestError, match=message):
        correlations(frame.lazy(), columns)


def test_blocked_library_returns_503(monkeypatch):
    def blocked(name):
        raise ImportError("DLL load failed")

    monkeypatch.setattr(common.importlib, "import_module", blocked)
    with pytest.raises(ServiceUnavailableError, match="scipy"):
        correlations(FRAME.lazy())


def test_endpoint(client, upload):
    upload()
    res = client.post(
        "/analysis/correlation", json={"file_id": "sprzedaz.csv", "method": "spearman"}
    )

    assert res.status_code == 200
    body = res.json()
    assert body["columns"] == ["sprzedaz", "ilosc"]
    assert body["pairs"][0]["r"] == pytest.approx(1.0)
    assert body["pairs"][0]["n"] == 3
    assert len(body["image"]) > 100


def test_endpoint_rejects_unknown_method_and_file(client, upload):
    upload()
    url = "/analysis/correlation"
    assert client.post(url, json={"file_id": "sprzedaz.csv", "method": "x"}).status_code == 422
    assert client.post(url, json={"file_id": "brak.csv"}).status_code == 404


SECTION = {"type": "correlation", "request": {"file_id": "sprzedaz.csv"}}


def test_report_section(client, upload, registry):
    upload()
    req = ReportRequest.model_validate({"title": "R", "sections": [SECTION]})

    html = render_report_html(build_report(req, registry))

    assert "Korelacje Pearsona" in html
    assert "sprzedaz – ilosc" in html
    assert html.count("data:image/png;base64,") == 1


def test_model_gets_formatted_aggregates(client, upload, registry):
    upload()
    section = AiDescriptionRequest.model_validate({"section": SECTION}).section

    facts = SECTION_BUILDERS["correlation"](section, registry)["facts"]

    assert facts["tabele"][0]["wiersze"][0]["r"] == "1"
    assert "Korelacja nie oznacza" in facts["interpretacja"]
    assert "image" not in facts
