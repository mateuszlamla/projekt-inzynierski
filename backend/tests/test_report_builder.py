import pytest
from pydantic import TypeAdapter, ValidationError

from app.exceptions import DatasetNotFoundError
from app.schemas.reports import ReportRequest, ReportSection
from app.services.datasets.registry import DatasetRegistry
from app.services.formatting import format_number
from app.services.reports.builder import build_report, describe_step
from app.services.reports.renderer import render_report_html
from tests.conftest import SALES_CSV

NBSP = " "


def _report(**kwargs) -> ReportRequest:
    return ReportRequest.model_validate({"title": "Raport", "file_id": "sprzedaz.csv", **kwargs})


@pytest.fixture
def loaded(registry):
    registry.load("sprzedaz.csv", SALES_CSV)
    return registry


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1234567, f"1{NBSP}234{NBSP}567"),
        (12345.5, f"12{NBSP}345,5"),
        (-12345.5, f"-12{NBSP}345,5"),
        # Liczby czterocyfrowe bez separatora, np. lata
        (1998, "1998"),
        (2016.748, "2016,748"),
        (9999.9996, f"10{NBSP}000"),
        (0.123456, "0,123"),
        (2.0, "2"),
        (-5.5e-14, "0"),
        (None, "—"),
        (float("nan"), "—"),
        (True, "tak"),
        ("Kraków", "Kraków"),
    ],
)
def test_format_number(value, expected):
    assert format_number(value) == expected


def _stats(file_id):
    return {"type": "descriptive", "request": {"file_id": file_id, "columns": None}}


def test_header_shows_uploaded_file_when_first_section_uses_filtered_data(loaded):
    params = {"column": "region", "operator": "eq", "value": "Kraków"}
    filtered = loaded.transform({"type": "filter", "params": params}, ["sprzedaz.csv"]).file_id
    req = _report(file_id=filtered, sections=[_stats(filtered), _stats("sprzedaz.csv")])

    report = build_report(req, loaded)

    assert [(d["file_id"], d["rows"]) for d in report["datasets"]] == [
        ("sprzedaz.csv", 4),
        (filtered, 2),
    ]
    assert report["datasets"][0]["steps"] == []
    assert report["datasets"][1]["steps"] == ["Filtr: region = Kraków"]
    assert [s["source"]["file_id"] for s in report["sections"]] == [filtered, "sprzedaz.csv"]
    html = render_report_html(report)
    assert [d["label"] for d in report["datasets"]] == ["Pełny zbiór", "A"]
    assert "Dane: A (Filtr: region = Kraków), liczba wierszy: 2" in html
    assert "Plik: sprzedaz.csv" in html


def test_header_lists_each_branch_with_its_own_steps(loaded):
    def keep(source, column, operator, value):
        params = {"column": column, "operator": operator, "value": value}
        return loaded.transform({"type": "filter", "params": params}, [source]).file_id

    krakow = keep("sprzedaz.csv", "region", "eq", "Kraków")
    krakow_a = keep(krakow, "produkt", "eq", "A")
    gdansk = keep("sprzedaz.csv", "region", "eq", "Gdańsk")
    sections = [_stats(krakow_a), _stats(gdansk)]

    datasets = build_report(_report(file_id=krakow_a, sections=sections), loaded)["datasets"]

    assert [(d["label"], d["rows"], d["steps"]) for d in datasets] == [
        ("Pełny zbiór", 4, []),
        ("A", 1, ["Filtr: region = Kraków", "Filtr: produkt = A"]),
        ("B", 1, ["Filtr: region = Gdańsk"]),
    ]


def test_join_names_the_other_file_and_its_steps(loaded):
    loaded.load("miasta.csv", "region,kraj\nKraków,PL\nGdańsk,PL\n".encode())
    params = {"column": "region", "operator": "eq", "value": "Kraków"}
    right = loaded.transform({"type": "filter", "params": params}, ["miasta.csv"]).file_id
    join = {"type": "join", "params": {"left_on": "region", "right_on": "region"}}
    joined = loaded.transform(join, ["sprzedaz.csv", right]).file_id

    datasets = build_report(_report(file_id=joined), loaded)["datasets"]

    assert [d["label"] for d in datasets] == ["sprzedaz.csv", "miasta.csv", "A"]
    assert datasets[2]["steps"] == [
        "Połączenie tabel po kolumnach region = region, z plikiem miasta.csv "
        "(po krokach: Filtr: region = Kraków)"
    ]


def test_single_dataset_sections_are_not_labelled(loaded):
    report = build_report(_report(sections=[_stats("sprzedaz.csv")]), loaded)

    assert len(report["datasets"]) == 1
    assert "source" not in report["sections"][0]


def test_dataset_summary_lists_cleaning_steps(loaded):
    loaded.get("sprzedaz.csv").add_step("drop_nulls", {"columns": ["sprzedaz"]})

    dataset = build_report(_report(), loaded)["datasets"][0]

    assert dataset == {
        "file_id": "sprzedaz.csv",
        "file_name": "sprzedaz.csv",
        "rows": 3,
        "columns": 4,
        "steps": ["Usunięcie wierszy z brakami w kolumnach: sprzedaz"],
        "label": "Zbiór",
    }


def test_dataset_summary_after_restart_has_no_steps(loaded):
    restarted = DatasetRegistry(loaded.storage_dir)

    dataset = build_report(_report(), restarted)["datasets"][0]

    assert dataset["rows"] == 4
    assert dataset["steps"] == []


def test_unknown_dataset_raises(registry):
    with pytest.raises(DatasetNotFoundError):
        build_report(_report(file_id="brak.csv"), registry)


def test_report_without_dataset(registry):
    report = build_report(ReportRequest(title="Notatka"), registry)

    assert report == {"title": "Notatka", "datasets": [], "sections": []}


def test_text_section_splits_paragraphs(loaded):
    sections = [{"type": "text", "heading": "Wnioski", "content": "Pierwszy.\n\n\nDrugi\nciąg."}]

    section = build_report(_report(sections=sections), loaded)["sections"][0]

    assert section == {
        "kind": "text",
        "heading": "Wnioski",
        "paragraphs": ["Pierwszy.", "Drugi\nciąg."],
    }


def test_chart_sections_render_images(loaded):
    sections = [
        {
            "type": "bar_chart",
            "request": {"file_id": "sprzedaz.csv", "x_col": "region", "y_col": "sprzedaz"},
        },
        {
            "type": "line_chart",
            "heading": "Trend",
            "request": {"file_id": "sprzedaz.csv", "x_col": "ilosc", "y_col": "sprzedaz"},
        },
    ]

    bar, line = build_report(_report(sections=sections), loaded)["sections"]

    assert bar["kind"] == line["kind"] == "chart"
    assert bar["heading"] == "Wykres słupkowy: Suma sprzedaz wg region"
    assert line["heading"] == "Trend"
    assert len(bar["image"]) > 100 and len(line["image"]) > 100


def test_unified_chart_sections_render_all_new_pipeline_charts(loaded):
    sections = [
        {
            "type": "chart",
            "request": {
                "file_id": "sprzedaz.csv",
                "chart_type": "scatter",
                "x_col": "ilosc",
                "y_col": "sprzedaz",
            },
        },
        {
            "type": "chart",
            "request": {
                "file_id": "sprzedaz.csv",
                "chart_type": "pie",
                "x_col": "region",
                "y_col": "sprzedaz",
            },
        },
        {
            "type": "chart",
            "request": {
                "file_id": "sprzedaz.csv",
                "chart_type": "heatmap",
                "x_col": "region",
                "y_col": "produkt",
            },
        },
        {
            "type": "chart",
            "request": {
                "file_id": "sprzedaz.csv",
                "chart_type": "box",
                "x_col": "region",
                "y_col": "sprzedaz",
            },
        },
        {
            "type": "line_chart",
            "request": {
                "file_id": "sprzedaz.csv",
                "x_col": "region",
                "y_col": "sprzedaz",
                "group_col": "produkt",
                "aggregation": "mean",
                "theme": "dark",
            },
        },
    ]

    built = build_report(_report(sections=sections), loaded)["sections"]

    assert [s["kind"] for s in built] == ["chart", "chart", "chart", "chart", "chart"]
    assert built[0]["heading"] == "Wykres punktowy: sprzedaz wg ilosc"
    assert built[1]["heading"] == "Wykres kołowy: Suma sprzedaz wg region"
    assert built[2]["heading"] == "Mapa ciepła: Suma produkt wg region"
    assert built[3]["heading"] == "Wykres pudełkowy: sprzedaz wg region"
    assert built[4]["heading"] == "Wykres liniowy: sprzedaz wg region (produkt)"
    assert all(len(s["image"]) > 100 for s in built)


def test_descriptive_section(loaded):
    sections = [{"type": "descriptive", "request": {"file_id": "sprzedaz.csv"}}]

    section = build_report(_report(sections=sections), loaded)["sections"][0]

    assert section["kind"] == "descriptive"
    assert section["heading"] == "Statystyki opisowe"
    assert section["rows_count"] == 4
    assert [row["column"] for row in section["numeric"]] == ["sprzedaz", "ilosc"]
    assert [row["column"] for row in section["categorical"]] == ["region", "produkt"]


def test_regression_section(loaded):
    request = {"file_id": "sprzedaz.csv", "x_col": "ilosc", "y_col": "sprzedaz"}
    sections = [{"type": "regression", "request": request}]

    section = build_report(_report(sections=sections), loaded)["sections"][0]

    assert section["heading"] == "Regresja liniowa: sprzedaz względem ilosc"
    metrics = {m["label"]: m["value"] for m in section["metrics"]}
    assert section["kind"] == "analysis"
    assert metrics == {
        "Równanie": "sprzedaz = 10 · ilosc + 0",
        "Współczynnik determinacji R²": "1",
        "Liczba obserwacji": "3",
    }
    assert section["tables"][0]["rows"][0][0] == "Nachylenie (ilosc)"


def test_failed_section_becomes_error_box(loaded):
    sections = [
        {"type": "descriptive", "request": {"file_id": "sprzedaz.csv", "columns": ["nie_ma"]}},
        {"type": "text", "content": "Dalsza część raportu."},
    ]

    error, text = build_report(_report(sections=sections), loaded)["sections"]

    assert error == {
        "kind": "error",
        "heading": "Statystyki opisowe",
        "message": "Kolumny nie istnieją w zbiorze danych: nie_ma",
    }
    assert text["kind"] == "text"


def test_unknown_section_type_is_rejected():
    with pytest.raises(ValidationError):
        TypeAdapter(ReportSection).validate_python({"type": "pie_chart", "request": {}})


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ({"type": "drop_nulls", "params": {}}, "Usunięcie wierszy z brakami w dowolnej kolumnie"),
        (
            {"type": "fill_null", "params": {"column": "ilosc", "value": 0}},
            "Uzupełnienie braków w kolumnie ilosc wartością 0",
        ),
        ({"type": "drop_duplicates", "params": {}}, "Usunięcie zduplikowanych wierszy"),
        (
            {"type": "filter", "params": {"column": "ilosc", "operator": "gt", "value": 5}},
            "Filtr: ilosc > 5",
        ),
        (
            {"type": "cast", "params": {"column": "ilosc", "target_type": "Float64"}},
            "Zmiana typu kolumny ilosc na Float64",
        ),
    ],
)
def test_describe_step(step, expected):
    assert describe_step(step) == expected
