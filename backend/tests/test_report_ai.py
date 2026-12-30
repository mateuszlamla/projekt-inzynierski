import pytest

from app.dependencies import get_describer
from app.exceptions import ServiceUnavailableError
from app.main import app
from app.schemas.reports import AiDescriptionRequest, ReportRequest
from app.services.ai.base import ResultDescriber
from app.services.reports.builder import build_report, describe_section
from app.services.reports.facts import (
    MAX_CHART_POINTS,
    chart_facts,
    polish_numbers,
    small_groups_warning,
)
from tests.conftest import SALES_CSV


class FakeDescriber(ResultDescriber):
    model_name = "fake-model"

    def __init__(self, text="Pierwszy akapit.\n\nDrugi akapit.", error=None):
        self.text = text
        self.error = error
        self.calls = []

    def describe(self, heading, facts):
        self.calls.append((heading, facts))
        if self.error:
            raise self.error
        return self.text


@pytest.fixture
def loaded(registry):
    registry.load("sprzedaz.csv", SALES_CSV)
    return registry


@pytest.fixture
def describer():
    fake = FakeDescriber()
    app.dependency_overrides[get_describer] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_describer, None)


def _report(*sections) -> ReportRequest:
    return ReportRequest.model_validate(
        {"title": "Raport", "file_id": "sprzedaz.csv", "sections": list(sections)}
    )


def _section(section: dict):
    return AiDescriptionRequest.model_validate({"section": section}).section


DESCRIPTIVE = {"type": "descriptive", "request": {"file_id": "sprzedaz.csv"}}
BAR = {
    "type": "bar_chart",
    "request": {"file_id": "sprzedaz.csv", "x_col": "region", "y_col": "sprzedaz"},
}
REGRESSION = {
    "type": "regression",
    "request": {"file_id": "sprzedaz.csv", "x_col": "ilosc", "y_col": "sprzedaz"},
}


# Raport wyświetla gotowy opis z żądania


def test_report_shows_description_from_request(loaded):
    section = {
        **DESCRIPTIVE,
        "ai_description": {"text": "Pierwszy.\n\nDrugi.", "model": "fake-model"},
    }

    result = build_report(_report(section), loaded)["sections"][0]

    assert result["kind"] == "descriptive"
    assert result["ai"] == {
        "model": "fake-model",
        "edited": False,
        "paragraphs": ["Pierwszy.", "Drugi."],
    }
    # Zestawienie dla modelu nie trafia do szablonu
    assert "facts" not in result


def test_section_without_description_has_no_ai_box(loaded):
    result = build_report(_report(DESCRIPTIVE), loaded)["sections"][0]

    assert "ai" not in result


def test_empty_description_is_rejected():
    with pytest.raises(ValueError):
        _report({**DESCRIPTIVE, "ai_description": {"text": "   "}})


def test_preview_and_pdf_do_not_call_model(client, upload, describer):
    upload()
    body = {
        "title": "Raport",
        "file_id": "sprzedaz.csv",
        "sections": [{**DESCRIPTIVE, "ai_description": {"text": "Opis.", "model": "m"}}],
    }

    res = client.post("/api/reports/preview", json=body)

    assert res.status_code == 200
    assert describer.calls == []


def test_preview_labels_edited_description(client, upload):
    upload()
    section = {
        **DESCRIPTIVE,
        "ai_description": {"text": "Poprawiony opis.", "model": "fake-model", "edited": True},
    }

    res = client.post(
        "/api/reports/preview",
        json={"title": "Raport", "file_id": "sprzedaz.csv", "sections": [section]},
    )

    assert res.status_code == 200
    assert "Opis wygenerowany przez model językowy fake-model" in res.text
    assert "i poprawiony przez autora raportu" in res.text
    assert "Poprawiony opis." in res.text


# Generowanie opisu jednej sekcji


def test_describe_section_returns_text_and_model(loaded):
    fake = FakeDescriber("Opis z modelu.")

    result = describe_section(_section(DESCRIPTIVE), loaded, fake)

    assert result == {"text": "Opis z modelu.", "model": "fake-model"}
    assert fake.calls[0][0] == "Statystyki opisowe"


def test_model_gets_only_aggregates_in_polish_notation(loaded):
    fake = FakeDescriber()

    describe_section(_section(DESCRIPTIVE), loaded, fake)

    _, facts = fake.calls[0]
    assert facts["liczba_wierszy"] == "4"
    numeric = {c["column"]: c for c in facts["kolumny_liczbowe"]}
    assert list(numeric) == ["sprzedaz", "ilosc"]
    assert all(isinstance(v, str) for v in numeric["sprzedaz"].values())
    # Wartości tekstowe pojawiają się tylko jako zliczenia najczęstszych wartości
    region = next(c for c in facts["kolumny_kategoryczne"] if c["column"] == "region")
    assert region["top_values"][0] == {"value": "Kraków", "count": "2"}


def test_chart_and_regression_facts(loaded):
    fake = FakeDescriber()

    describe_section(_section(BAR), loaded, fake)
    describe_section(_section(REGRESSION), loaded, fake)

    (_, bar_facts), (_, regression_facts) = fake.calls
    assert bar_facts["typ_wykresu"] == "słupkowy"
    assert bar_facts["wartosci_na_osi_y"] == "Suma kolumny sprzedaz dla każdej wartości region"
    # Liczba słupków ma własną nazwę, żeby model nie brał jej za liczbę obserwacji
    assert bar_facts["liczba_slupkow"] == "2"
    assert "liczba_punktow" not in bar_facts
    assert {p["x"]: p["y"] for p in bar_facts["punkty"]} == {"Kraków": "400", "Gdańsk": "200"}
    assert regression_facts["Równanie"] == "sprzedaz = 10 · ilosc + 0"
    assert regression_facts["Współczynnik determinacji R²"] == "1"
    assert regression_facts["Liczba obserwacji"] == "3"
    assert regression_facts["tabele"][0]["wiersze"][0]["Wartość"] == "10"


def test_unified_chart_facts_provide_only_aggregates_for_ai(loaded):
    fake = FakeDescriber()
    for chart_type, x_col, y_col in [
        ("scatter", "ilosc", "sprzedaz"),
        ("pie", "region", "sprzedaz"),
        ("heatmap", "region", "produkt"),
        ("box", "region", "sprzedaz"),
    ]:
        sec = _section(
            {
                "type": "chart",
                "request": {
                    "file_id": "sprzedaz.csv",
                    "chart_type": chart_type,
                    "x_col": x_col,
                    "y_col": y_col,
                },
            }
        )
        describe_section(sec, loaded, fake)

    types = [facts["typ_wykresu"] for _, facts in fake.calls]
    assert types == ["punktowy", "kołowy", "mapa ciepła", "pudełkowy"]
    scatter_facts = fake.calls[0][1]
    assert "punkty" not in scatter_facts
    assert scatter_facts["liczba_obserwacji"] == "3"
    box_facts = fake.calls[3][1]
    assert box_facts["liczba_grup"] == "2"
    assert "mediana" in box_facts["rozklady_grup"][0]


def test_api_generates_description(client, upload, describer):
    upload()

    res = client.post("/api/reports/ai-description", json={"section": DESCRIPTIVE})

    assert res.status_code == 200
    assert res.json() == {"text": "Pierwszy akapit.\n\nDrugi akapit.", "model": "fake-model"}


def test_api_returns_503_when_model_fails(client, upload, describer):
    upload()
    describer.error = ServiceUnavailableError("Brak połączenia z modelem.")

    res = client.post("/api/reports/ai-description", json={"section": DESCRIPTIVE})

    assert res.status_code == 503
    assert res.json() == {"detail": "Brak połączenia z modelem."}


def test_api_reports_broken_section_without_calling_model(client, upload, describer):
    upload()
    broken = {"type": "descriptive", "request": {"file_id": "sprzedaz.csv", "columns": ["nie_ma"]}}

    res = client.post("/api/reports/ai-description", json={"section": broken})

    assert res.status_code == 422
    assert describer.calls == []


def test_api_rejects_text_section(client, describer):
    res = client.post(
        "/api/reports/ai-description",
        json={"section": {"type": "text", "content": "Akapit"}},
    )

    assert res.status_code == 422


# Zestawienia dla modelu


def test_long_line_series_is_sampled_evenly():
    x = list(range(100))
    y = [float(v) for v in x]

    facts = chart_facts("liniowy", "dzien", "sprzedaz", x, y, evenly_sampled=True)

    points = facts["punkty_wybrane_rownomiernie"]
    assert len(points) == MAX_CHART_POINTS
    assert points[0] == {"x": "0", "y": "0"}
    assert points[-1] == {"x": "99", "y": "99"}
    assert facts["maksimum"] == {"x": "99", "y": "99"}
    assert facts["liczba_punktow"] == "100"


def test_bar_facts_have_row_counts_and_warn_about_small_groups():
    facts = chart_facts(
        "słupkowy",
        "rok",
        "cena",
        ["1998", "2019"],
        [19990.0, 16718.9],
        rows=[1, 1286],
        warn_small_groups=True,
    )

    assert facts["maksimum"] == {"x": "1998", "y": "19\xa0990", "liczba_wierszy": "1"}
    assert facts["punkty"][1]["liczba_wierszy"] == "1286"
    assert facts["zastrzezenia"] == [
        "Mniej niż 5 wierszy mają słupki: 1998 (wierszy: 1). Ich wartości mogą być przypadkowe."
    ]


def test_long_list_of_small_groups_is_shortened():
    x = [str(i) for i in range(12)]

    warning = small_groups_warning(x, [1] * 12)

    assert "9 (wierszy: 1) i 2 innych." in warning
    assert small_groups_warning(x, [5] * 12) is None


def test_polish_numbers_keeps_text_and_booleans():
    facts = {"a": 12345.678, "b": [1998, 0.5], "c": "tekst", "d": True, "e": None}

    assert polish_numbers(facts) == {
        "a": "12 345,678",
        "b": ["1998", "0,5"],
        "c": "tekst",
        "d": True,
        "e": None,
    }
