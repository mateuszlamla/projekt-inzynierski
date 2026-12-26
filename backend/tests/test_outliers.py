import json

import polars as pl
import pytest

from app.exceptions import InvalidRequestError
from app.schemas.reports import AiDescriptionRequest, ReportRequest
from app.services.analysis.outliers import MAX_ROW_INDICES, find_outliers
from app.services.reports.builder import SECTION_BUILDERS, build_report
from app.services.reports.renderer import render_report_html

# Kwartyle 1..9 i 100 (interpolacja liniowa): Q1 = 3,25, Q3 = 7,75, IQR = 4,5
VALUES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 100]
FRAME = pl.DataFrame({"v": VALUES, "ok": range(10), "nazwa": list("abcdefghij")})


def test_iqr_known_bounds():
    result = find_outliers(FRAME.lazy())

    v, ok = result["columns"]
    assert (v["lower_bound"], v["upper_bound"]) == (3.25 - 6.75, 7.75 + 6.75)
    assert v["row_indices"] == [9]
    assert v["outliers_percent"] == 10
    assert ok["outliers_count"] == 0
    assert result["rows_with_outliers"] == 1
    assert "ma 1 z 10 wierszy (10%)" in result["interpretation"]
    assert "w kolumnie v: 10% wartości" in result["interpretation"]
    json.dumps(result, allow_nan=False)


def test_zscore_uses_sample_standard_deviation():
    series = pl.Series(VALUES)
    result = find_outliers(FRAME.lazy(), ["v"], "zscore", 2)

    column = result["columns"][0]
    assert column["upper_bound"] == pytest.approx(series.mean() + 2 * series.std())
    assert column["row_indices"] == [9]
    # Przy domyślnym progu 3 pojedyncza wartość zawyża odchylenie i sama się ukrywa
    assert find_outliers(FRAME.lazy(), ["v"], "zscore")["rows_with_outliers"] == 0


def test_threshold_changes_result():
    assert find_outliers(FRAME.lazy(), ["v"], "iqr", 50)["rows_with_outliers"] == 0


def test_row_with_outliers_in_two_columns_is_counted_once():
    result = find_outliers(pl.DataFrame({"a": VALUES, "b": VALUES}).lazy())

    assert result["rows_with_outliers"] == 1


def test_missing_values_are_not_outliers():
    lf = pl.DataFrame({"v": [*map(float, VALUES), None, float("nan"), float("inf")]}).lazy()

    result = find_outliers(lf)

    assert result["columns"][0]["count"] == 10
    assert result["columns"][0]["row_indices"] == [9]


@pytest.mark.parametrize("method", ["iqr", "zscore"])
def test_constant_column_has_no_outliers(method):
    # Średnia z wielu 0,1 różni się od 0,1 o błąd zaokrąglenia
    result = find_outliers(pl.DataFrame({"v": [0.1] * 1001}).lazy(), None, method)

    assert result["rows_with_outliers"] == 0
    assert result["interpretation"].startswith("Nie znaleziono")


def test_zero_iqr_and_empty_column_give_warnings():
    empty = pl.Series([None] * 10, dtype=pl.Float64)
    lf = pl.DataFrame({"v": [5] * 9 + [6], "puste": empty}).lazy()

    warnings = find_outliers(lf)["warnings"]

    assert "bez wystarczających danych: puste" in warnings[0]
    assert "Rozstęp ćwiartkowy wynosi 0" in warnings[1]


def test_row_indices_are_limited_but_count_is_full():
    n = MAX_ROW_INDICES + 5
    lf = pl.DataFrame({"v": [0] * (10 * n) + [1] * n}).lazy()

    column = find_outliers(lf)["columns"][0]

    assert column["outliers_count"] == n
    assert len(column["row_indices"]) == MAX_ROW_INDICES


@pytest.mark.parametrize(
    ("columns", "message"),
    [(["nazwa"], "wymaga kolumn liczbowych"), ([], "co najmniej jedną"), (["x"], "nie istnieją")],
)
def test_invalid_columns(columns, message):
    with pytest.raises(InvalidRequestError, match=message):
        find_outliers(FRAME.lazy(), columns)


def test_endpoint(client, upload):
    upload(FRAME.write_csv().encode(), "v.csv")
    url = "/analysis/outliers"

    body = client.post(url, json={"file_id": "v.csv", "columns": ["v"]}).json()

    assert body["threshold"] == 1.5
    assert body["columns"][0]["row_indices"] == [9]
    assert client.post(url, json={"file_id": "v.csv", "threshold": 0}).status_code == 422
    assert client.post(url, json={"file_id": "v.csv", "method": "x"}).status_code == 422


def test_report_section_and_facts(client, upload, registry):
    upload(FRAME.write_csv().encode(), "v.csv")
    section = {"type": "outliers", "request": {"file_id": "v.csv"}}

    req = ReportRequest.model_validate({"title": "R", "sections": [section]})
    html = render_report_html(build_report(req, registry))
    parsed = AiDescriptionRequest.model_validate({"section": section}).section
    facts = SECTION_BUILDERS["outliers"](parsed, registry)["facts"]

    assert "Granice i liczba wartości odstających" in html
    assert facts["tabele"][0]["wiersze"][0]["Górna granica"] == "14,5"
    # Model dostaje tylko agregaty, bez numerów wierszy
    assert "row_indices" not in json.dumps(facts)
