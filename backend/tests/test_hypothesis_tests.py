import json

import numpy as np
import polars as pl
import pytest
from scipy import stats

from app.exceptions import InvalidRequestError
from app.schemas.reports import AiDescriptionRequest, ReportRequest
from app.services.analysis.hypothesis_tests import (
    MAX_TABLE_ROWS,
    chi_square,
    group_values,
    t_test_independent,
    t_test_paired,
)
from app.services.reports.builder import SECTION_BUILDERS, build_report
from app.services.reports.renderer import render_report_html

# Dane Studenta (1908): dodatkowe godziny snu po dwóch lekach u tych samych 10 osób.
# Wyniki znane z dokumentacji R (sleep): Welch t = -1,8608, df = 17,776, p = 0,07939;
# próby sparowane t = -4,0621, df = 9, p = 0,002833.
DRUG_1 = [0.7, -1.6, -0.2, -1.2, -0.1, 3.4, 3.7, 0.8, 0.0, 2.0]
DRUG_2 = [1.9, 0.8, 1.1, 0.1, -0.1, 4.4, 5.5, 1.6, 4.6, 3.4]
LONG = pl.DataFrame({"sen": DRUG_1 + DRUG_2, "lek": ["1"] * 10 + ["2"] * 10})
WIDE = pl.DataFrame({"a": DRUG_1, "b": DRUG_2})


def test_independent_matches_published_result():
    result = t_test_independent(LONG.lazy(), "sen", "lek")

    assert result["t_statistic"] == pytest.approx(-1.8608, abs=1e-4)
    assert result["degrees_of_freedom"] == pytest.approx(17.776, abs=1e-3)
    assert result["p_value"] == pytest.approx(0.07939, abs=1e-5)
    assert result["difference_ci"] == pytest.approx([-3.3654832, 0.2054832], abs=1e-6)
    # Różnica średnich -1,58 podzielona przez wspólne odchylenie standardowe
    pooled = np.sqrt((np.var(DRUG_1, ddof=1) + np.var(DRUG_2, ddof=1)) / 2)
    assert result["cohens_d"] == pytest.approx(-1.58 / pooled)
    assert "Nie wykazano istotnej różnicy średnich sen w grupach 1 i 2" in result["interpretation"]


def test_paired_matches_published_result():
    result = t_test_paired(WIDE.lazy(), "a", "b")

    assert result["t_statistic"] == pytest.approx(-4.0621, abs=1e-4)
    assert result["degrees_of_freedom"] == 9
    assert result["p_value"] == pytest.approx(0.002833, abs=1e-6)
    assert "różnią się istotnie statystycznie (p = 0,003" in result["interpretation"]
    json.dumps(result, allow_nan=False)


def test_groups_can_be_chosen_and_order_sets_the_sign():
    extra = pl.concat([LONG, pl.DataFrame({"sen": [9.0, 8.0], "lek": ["3", "3"]})]).lazy()

    result = t_test_independent(extra, "sen", "lek", "2", "1")

    assert result["t_statistic"] == pytest.approx(1.8608, abs=1e-4)
    with pytest.raises(InvalidRequestError, match="Wybierz grupy"):
        t_test_independent(extra, "sen", "lek")


def test_missing_values_are_ignored():
    lf = pl.DataFrame({"a": [*DRUG_1, None, 5.0], "b": [*DRUG_2, 1.0, float("nan")]}).lazy()

    assert t_test_paired(lf, "a", "b")["groups"][0]["count"] == 10


def test_small_skewed_sample_gives_warning():
    skewed = [1.0, 1.1, 1.2, 1.1, 1.0, 1.3, 1.2, 30.0]
    lf = pl.DataFrame({"v": skewed + DRUG_1, "g": ["x"] * 8 + ["y"] * 10}).lazy()

    warnings = t_test_independent(lf, "v", "g")["warnings"]

    assert len(warnings) == 1
    assert warnings[0].startswith("Grupa x: mała próba (N = 8)")


@pytest.mark.parametrize(
    ("frame", "args", "message"),
    [
        (LONG, ("lek", "sen"), "wymaga kolumn liczbowych"),
        (LONG, ("sen", "sen"), "muszą być różne"),
        (LONG, ("sen", "lek", "1", "9"), "Grupa 9 ma za mało wartości"),
        (LONG, ("sen", "lek", "1", "1"), "dwie różne grupy"),
        (pl.DataFrame({"v": [1, 1, 2, 2], "g": list("aabb")}), ("v", "g"), "są stałe"),
    ],
)
def test_independent_invalid_input(frame, args, message):
    with pytest.raises(InvalidRequestError, match=message):
        t_test_independent(frame.lazy(), *args)


def test_paired_invalid_input():
    lf = pl.DataFrame({"a": [1, 2, 3], "b": [2, 3, 4]}).lazy()
    with pytest.raises(InvalidRequestError, match="taka sama w każdej parze"):
        t_test_paired(lf, "a", "b")
    with pytest.raises(InvalidRequestError, match="różne kolumny"):
        t_test_paired(lf, "a", "a")


def _from_table(table: list[list[int]]) -> pl.LazyFrame:
    rows = [
        (f"w{i}", f"k{j}")
        for i, row in enumerate(table)
        for j, count in enumerate(row)
        for _ in range(count)
    ]
    return pl.DataFrame(rows, schema=["wiersz", "kolumna"], orient="row").lazy()


def test_chi_square_known_table():
    # Oczekiwane liczebności: 12, 18, 28, 42, więc chi² = 64/12 + 64/18 + 64/28 + 64/42 = 12,698
    lf = _from_table([[20, 10], [20, 50]])

    result = chi_square(lf, "wiersz", "kolumna")

    assert np.array(result["expected"]) == pytest.approx(np.array([[12, 18], [28, 42]]))
    # Statystyka z poprawką Yatesa, V Craméra bez niej
    corrected = sum(7.5**2 / e for e in (12, 18, 28, 42))
    assert result["chi2"] == pytest.approx(corrected)
    assert result["p_value"] == pytest.approx(stats.chi2.sf(corrected, 1))
    assert result["cramers_v"] == pytest.approx(
        np.sqrt(sum(64 / e for e in (12, 18, 28, 42)) / 100)
    )
    assert "są zależne" in result["interpretation"]
    assert "umiarkowany" in result["interpretation"]
    assert result["warnings"] == []
    json.dumps(result, allow_nan=False)


def test_chi_square_puts_fewer_categories_in_columns():
    result = chi_square(_from_table([[5, 6, 7], [8, 9, 0]]), "wiersz", "kolumna")

    assert result["row_column"] == "kolumna"
    assert result["observed"] == [[5, 8], [6, 9], [7, 0]]
    assert result["degrees_of_freedom"] == 2
    assert result["tables"][0]["rows"][2] == ["k2", "7", "0", "7"]


def test_chi_square_warns_about_low_expected_counts():
    result = chi_square(_from_table([[2, 1], [1, 3]]), "wiersz", "kolumna")

    assert "Liczebności oczekiwane poniżej 5 ma 100% komórek" in result["warnings"][0]
    assert result["interpretation"].startswith("Nie wykazano istotnego związku")


def test_chi_square_invalid_input():
    many = [str(i) for i in range(MAX_TABLE_ROWS + 1)]
    lf = pl.DataFrame(
        {"a": many, "b": ["x", *["y"] * MAX_TABLE_ROWS], "c": ["z"] * len(many)}
    ).lazy()
    with pytest.raises(InvalidRequestError, match="Za dużo kategorii"):
        chi_square(lf, "a", "b")
    with pytest.raises(InvalidRequestError, match="dwie różne wartości"):
        chi_square(lf, "b", "c")


def test_group_values_are_sorted_by_count():
    lf = pl.DataFrame({"g": ["b", "a", "b", None]}).lazy()

    assert group_values(lf, "g") == {
        "values": [{"value": "b", "count": 2}, {"value": "a", "count": 1}],
        "truncated": False,
    }


@pytest.fixture
def sleep_file(upload):
    upload(LONG.write_csv().encode(), "sen.csv")
    return "sen.csv"


def test_endpoints(client, sleep_file):
    groups = client.post("/analysis/group-values", json={"file_id": sleep_file, "column": "lek"})
    assert [v["value"] for v in groups.json()["values"]] == ["1", "2"]

    request = {
        "variant": "independent",
        "file_id": sleep_file,
        "value_col": "sen",
        "group_col": "lek",
    }
    res = client.post("/analysis/t-test", json=request)
    assert res.status_code == 200
    assert res.json()["p_value"] == pytest.approx(0.07939, abs=1e-5)

    assert client.post("/analysis/t-test", json={**request, "variant": "x"}).status_code == 422
    chi = client.post(
        "/analysis/chi-square", json={"file_id": sleep_file, "col_a": "lek", "col_b": "lek"}
    )
    assert chi.status_code == 422


def test_report_sections_and_facts(client, upload, registry):
    upload()
    paired = {"variant": "paired", "file_id": "sprzedaz.csv", "col_a": "sprzedaz", "col_b": "ilosc"}
    chi = {"file_id": "sprzedaz.csv", "col_a": "region", "col_b": "produkt"}
    sections = [{"type": "t_test", "request": paired}, {"type": "chi_square", "request": chi}]

    req = ReportRequest.model_validate({"title": "R", "sections": sections})
    html = render_report_html(build_report(req, registry))

    assert "Test t-Studenta: sprzedaz i ilosc" in html
    assert "Test chi-kwadrat: region i produkt" in html
    assert "Nie udało się przygotować" not in html
    section = AiDescriptionRequest.model_validate({"section": sections[0]}).section
    facts = SECTION_BUILDERS["t_test"](section, registry)["facts"]
    assert facts["Test"] == "t, próby sparowane"
