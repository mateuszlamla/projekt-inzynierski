"""
Składanie raportu: każda sekcja jest przeliczana istniejącymi serwisami na aktualnych
danych (po krokach czyszczenia), a wynik trafia do szablonu jako prosty słownik.
"""

from collections.abc import Callable

import polars as pl

from app.exceptions import AppError
from app.schemas.charts import ChartRenderRequest
from app.schemas.reports import (
    BarChartSection,
    ChartSection,
    ChiSquareSection,
    CorrelationSection,
    DescriptiveSection,
    KMeansSection,
    LineChartSection,
    OutliersSection,
    PCASection,
    RegressionSection,
    ReportRequest,
    TextSection,
    TTestSection,
)
from app.services.ai.base import ResultDescriber
from app.services.analysis.clustering import kmeans
from app.services.analysis.correlation import METHODS, correlations
from app.services.analysis.descriptive_stats import describe
from app.services.analysis.hypothesis_tests import chi_square, t_test
from app.services.analysis.outliers import find_outliers
from app.services.analysis.pca import pca
from app.services.analysis.regression import linear_regression
from app.services.charts.aggregation import AGGREGATION_LABELS
from app.services.charts.bar_chart import build_bar_chart
from app.services.charts.static_chart import build_static_chart_with_payload
from app.services.datasets.registry import DatasetRegistry
from app.services.reports.facts import (
    analysis_facts,
    chart_facts,
    descriptive_facts,
    unified_chart_facts,
)

FILTER_OPERATORS = {
    "eq": "=",
    "neq": "≠",
    "gt": ">",
    "gte": "≥",
    "lt": "<",
    "lte": "≤",
    "contains": "zawiera",
    "in": "jest na liście",
    "not_in": "nie jest na liście",
    "is_null": "jest puste",
    "not_null": "nie jest puste",
}

# Nagłówki sekcji, których nie udało się przeliczyć i nie mają nagłówka od użytkownika
FALLBACK_HEADINGS = {
    "text": "Tekst",
    "bar_chart": "Wykres słupkowy",
    "line_chart": "Wykres liniowy",
    "chart": "Wykres",
    "descriptive": "Statystyki opisowe",
    "regression": "Regresja liniowa",
    "correlation": "Korelacje",
    "t_test": "Test t-Studenta",
    "chi_square": "Test chi-kwadrat",
    "outliers": "Wartości odstające",
    "kmeans": "Klasteryzacja k-średnich",
    "pca": "Analiza głównych składowych (PCA)",
}


def describe_step(step: dict) -> str:
    """Krok czyszczenia opisany dla czytelnika raportu."""
    t = step.get("type")
    p = step.get("params") or {}
    columns = ", ".join(p.get("columns") or [])

    if t == "drop_nulls":
        if columns:
            return f"Usunięcie wierszy z brakami w kolumnach: {columns}"
        return "Usunięcie wierszy z brakami w dowolnej kolumnie"
    if t == "fill_null":
        column = p.get("column") or columns
        how = {"mean": "średnią", "median": "medianą", "mode": "najczęstszą wartością"}.get(
            p.get("strategy"), f"wartością {p.get('value')}"
        )
        return f"Uzupełnienie braków w kolumnie {column} {how}"
    if t == "drop_duplicates":
        if columns:
            return f"Usunięcie duplikatów według kolumn: {columns}"
        return "Usunięcie zduplikowanych wierszy"
    if t == "filter":
        operator = FILTER_OPERATORS.get(p.get("operator"), p.get("operator"))
        value = p.get("value")
        if isinstance(value, list):
            value = "; ".join(map(str, value))
        return f"Filtr: {p.get('column')} {operator}" + ("" if value is None else f" {value}")
    if t == "cast":
        return f"Zmiana typu kolumny {p.get('column')} na {p.get('target_type')}"
    if t == "join":
        return f"Połączenie tabel po kolumnach {p.get('left_on')} = {p.get('right_on')}"
    return f"Krok: {t}"


def _all_steps(registry: DatasetRegistry, file_id: str) -> list[str]:
    """Kroki od wgranego pliku (dla połączenia: po lewej gałęzi) do tego zbioru."""
    manager = registry.get(file_id)
    before = []
    if manager.recipe:
        before = _all_steps(registry, manager.recipe["sources"][0])
        operation = describe_step(manager.recipe["operation"])
        if manager.recipe["operation"]["type"] == "join":
            operation = _describe_join(registry, manager.recipe, operation)
        before.append(operation)
    own = [describe_step(s) for s in manager.pipeline_steps if s.get("enabled", True)]
    return before + own


def _describe_join(registry: DatasetRegistry, recipe: dict, description: str) -> str:
    """Dopisuje do połączenia drugi plik i kroki, które przeszedł przed połączeniem."""
    right = recipe["sources"][1]
    names = [registry.get(root).file_name for root in _uploaded_sources(registry, right)]
    steps = _all_steps(registry, right)
    after = f" (po krokach: {'; '.join(steps)})" if steps else ""
    return f"{description}, z plikiem {' i '.join(names)}{after}"


def _letter(index: int) -> str:
    """A, B, …, Z, AA, AB, …"""
    head, tail = divmod(index, 26)
    return (_letter(head - 1) if head else "") + chr(ord("A") + tail)


def _dataset_summary(registry: DatasetRegistry, file_id: str) -> dict:
    manager = registry.get(file_id)
    return {
        "file_id": file_id,
        "file_name": manager.file_name,
        "rows": manager.rows_count,
        "columns": len(manager.columns),
        "steps": _all_steps(registry, file_id),
    }


def _uploaded_sources(registry: DatasetRegistry, file_id: str) -> list[str]:
    """Wgrane pliki, z których powstał zbiór (po połączeniu jest ich więcej niż jeden)."""
    recipe = registry.get(file_id).recipe
    if not recipe:
        return [file_id]
    return [root for source in recipe["sources"] for root in _uploaded_sources(registry, source)]


def _section_file_id(section) -> str | None:
    request = getattr(section, "request", None)
    return request.file_id if request else None


def _report_datasets(req: ReportRequest, registry: DatasetRegistry) -> list[dict]:
    """
    Zbiory opisane w nagłówku: najpierw wgrane pliki w całości, potem powstałe z nich
    zbiory, na których liczone są sekcje. Sam zbiór z pierwszej sekcji nie wystarcza,
    bo po filtrze nagłówek podawałby jego liczbę wierszy jako rozmiar danych.
    """
    if not req.file_id:
        return []
    used = [req.file_id]
    for section in req.sections:
        file_id = _section_file_id(section)
        if not file_id:
            continue
        try:
            registry.get(file_id)
        except AppError:
            # Brak zbioru zgłosi sama sekcja
            continue
        used.append(file_id)

    roots = []
    for file_id in used:
        try:
            roots += _uploaded_sources(registry, file_id)
        except AppError:
            # Źródło usunięte: zostaje sam zbiór pochodny (nieznany req.file_id da 404 niżej)
            continue
    summaries = [_dataset_summary(registry, file_id) for file_id in dict.fromkeys(roots + used)]
    uploaded = [s for s in summaries if not registry.get(s["file_id"]).recipe]
    # Krótkie oznaczenia zamiast nazw typu „plik.csv → filtr → filtr”: tabela i sekcje
    # pokazują kroki, które odróżniają gałęzie
    derived = 0
    for summary in summaries:
        if summary in uploaded:
            if len(uploaded) > 1:
                summary["label"] = summary["file_name"]
            else:
                summary["label"] = "Zbiór" if summary["steps"] else "Pełny zbiór"
        else:
            summary["label"] = _letter(derived)
            derived += 1
    return summaries


def _text(section: TextSection, registry: DatasetRegistry) -> dict:
    paragraphs = [p.strip() for p in section.content.split("\n\n") if p.strip()]
    return {"kind": "text", "heading": section.heading, "paragraphs": paragraphs}


CHART_TYPE_HEADINGS = {
    "bar": "Wykres słupkowy",
    "line": "Wykres liniowy",
    "scatter": "Wykres punktowy",
    "pie": "Wykres kołowy",
    "heatmap": "Mapa ciepła",
    "box": "Wykres pudełkowy",
}


def _bar_chart(section: BarChartSection, registry: DatasetRegistry) -> dict:
    req = section.request
    agg_name = AGGREGATION_LABELS.get(req.aggregation, "Wartość")
    lf = registry.get_lazy_frame(req.file_id)
    if req.group_col:
        render_req = ChartRenderRequest(chart_type="bar", **req.model_dump())
        result, payload = build_static_chart_with_payload(lf, render_req)
        heading = (
            section.heading
            or req.title
            or f"Wykres słupkowy: {agg_name} {req.y_col} wg {req.x_col} ({req.group_col})"
        )
        return {
            "kind": "chart",
            "heading": heading,
            "image": result["image"],
            "facts": unified_chart_facts(
                "bar", req.x_col, req.y_col, payload, agg_name, req.group_col
            ),
        }

    result = build_bar_chart(lf, req)
    return {
        "kind": "chart",
        "heading": section.heading or f"Wykres słupkowy: {agg_name} {req.y_col} wg {req.x_col}",
        "image": result["image"],
        "facts": chart_facts(
            "słupkowy",
            req.x_col,
            req.y_col,
            **result["data"],
            aggregation=agg_name,
            count_key="liczba_slupkow",
            warn_small_groups=req.aggregation in ("mean", "median"),
        ),
    }


def _line_chart(section: LineChartSection, registry: DatasetRegistry) -> dict:
    req = section.request
    lf = registry.get_lazy_frame(req.file_id)
    agg_name = (
        None
        if req.aggregation in ("none", "raw")
        else AGGREGATION_LABELS.get(req.aggregation, "Suma")
    )
    render_req = ChartRenderRequest(chart_type="line", **req.model_dump())
    result, payload = build_static_chart_with_payload(lf, render_req)
    default_heading = f"Wykres liniowy: {req.y_col} wg {req.x_col}"
    if req.group_col:
        default_heading += f" ({req.group_col})"
    return {
        "kind": "chart",
        "heading": section.heading or req.title or default_heading,
        "image": result["image"],
        "facts": unified_chart_facts(
            "line", req.x_col, req.y_col, payload, agg_name, req.group_col
        ),
    }


def _chart(section: ChartSection, registry: DatasetRegistry) -> dict:
    req = section.request
    ct = (req.chart_type or "bar").lower()
    lf = registry.get_lazy_frame(req.file_id)
    result, payload = build_static_chart_with_payload(lf, req)
    type_label = CHART_TYPE_HEADINGS.get(ct, "Wykres")
    agg_name = (
        None
        if ct in ("scatter", "box") or req.aggregation in ("none", "raw")
        else AGGREGATION_LABELS.get(req.aggregation, "Wartość")
    )
    detail = f"{agg_name} {req.y_col} wg {req.x_col}" if agg_name else f"{req.y_col} wg {req.x_col}"
    if req.group_col:
        detail += f" ({req.group_col})"
    return {
        "kind": "chart",
        "heading": section.heading or req.title or f"{type_label}: {detail}",
        "image": result["image"],
        "facts": unified_chart_facts(ct, req.x_col, req.y_col, payload, agg_name, req.group_col),
    }


def _descriptive(section: DescriptiveSection, registry: DatasetRegistry) -> dict:
    req = section.request
    result = describe(registry.get_lazy_frame(req.file_id), req.columns)
    return {
        "kind": "descriptive",
        "heading": section.heading or "Statystyki opisowe",
        "interpretation": result["interpretation"],
        "rows_count": result["rows_count"],
        "numeric": result["numeric"],
        "categorical": result["categorical"],
        "facts": descriptive_facts(result),
    }


def _analysis(heading: str, result: dict) -> dict:
    """Sekcja analizy w postaci opisanej w services/analysis/common.py."""
    return {
        "kind": "analysis",
        "heading": heading,
        **{
            key: result[key] for key in ("interpretation", "metrics", "tables", "warnings", "image")
        },
        "facts": analysis_facts(result),
    }


def _regression(section: RegressionSection, registry: DatasetRegistry) -> dict:
    req = section.request
    result = linear_regression(registry.get_lazy_frame(req.file_id), req.x_col, req.y_col)
    heading = section.heading or f"Regresja liniowa: {req.y_col} względem {req.x_col}"
    return _analysis(heading, result)


def _correlation(section: CorrelationSection, registry: DatasetRegistry) -> dict:
    req = section.request
    result = correlations(registry.get_lazy_frame(req.file_id), req.columns, req.method)
    return _analysis(section.heading or f"Korelacje {METHODS[req.method]}", result)


def _t_test(section: TTestSection, registry: DatasetRegistry) -> dict:
    req = section.request
    result = t_test(registry.get_lazy_frame(req.file_id), req)
    if req.variant == "paired":
        subject = f"{req.col_a} i {req.col_b}"
    else:
        subject = f"{req.value_col} według {req.group_col}"
    return _analysis(section.heading or f"Test t-Studenta: {subject}", result)


def _chi_square(section: ChiSquareSection, registry: DatasetRegistry) -> dict:
    req = section.request
    result = chi_square(registry.get_lazy_frame(req.file_id), req.col_a, req.col_b)
    return _analysis(section.heading or f"Test chi-kwadrat: {req.col_a} i {req.col_b}", result)


def _outliers(section: OutliersSection, registry: DatasetRegistry) -> dict:
    req = section.request
    lf = registry.get_lazy_frame(req.file_id)
    result = find_outliers(lf, req.columns, req.method, req.threshold)
    return _analysis(section.heading or "Wartości odstające", result)


def _kmeans(section: KMeansSection, registry: DatasetRegistry) -> dict:
    req = section.request
    result = kmeans(registry.get_lazy_frame(req.file_id), req.columns, req.k, req.standardize)
    return _analysis(section.heading or "Klasteryzacja k-średnich", result)


def _pca(section: PCASection, registry: DatasetRegistry) -> dict:
    req = section.request
    result = pca(registry.get_lazy_frame(req.file_id), req.columns, req.components, req.standardize)
    return _analysis(section.heading or "Analiza głównych składowych (PCA)", result)


SECTION_BUILDERS: dict[str, Callable[..., dict]] = {
    "text": _text,
    "bar_chart": _bar_chart,
    "line_chart": _line_chart,
    "chart": _chart,
    "descriptive": _descriptive,
    "regression": _regression,
    "correlation": _correlation,
    "t_test": _t_test,
    "chi_square": _chi_square,
    "outliers": _outliers,
    "kmeans": _kmeans,
    "pca": _pca,
}


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in text.split("\n\n") if p.strip()]


def _build_section(section, registry: DatasetRegistry) -> dict:
    try:
        result = SECTION_BUILDERS[section.type](section, registry)
    except (AppError, pl.exceptions.PolarsError) as exc:
        # Jedna wadliwa sekcja nie blokuje reszty raportu
        message = exc.message if isinstance(exc, AppError) else str(exc)
        heading = section.heading or FALLBACK_HEADINGS[section.type]
        return {"kind": "error", "heading": heading, "message": message}

    # Zestawienie dla modelu jest potrzebne tylko przy generowaniu opisu, szablon go nie używa
    result.pop("facts", None)
    ai = getattr(section, "ai_description", None)
    if ai is not None:
        result["ai"] = {"model": ai.model, "edited": ai.edited, "paragraphs": _paragraphs(ai.text)}
    return result


def build_report(req: ReportRequest, registry: DatasetRegistry) -> dict:
    """
    Dane do szablonu raportu. Nieznany zbiór w nagłówku zgłasza DatasetNotFoundError (404),
    błąd pojedynczej sekcji trafia do raportu jako komunikat w miejscu tej sekcji.
    Opisy AI przychodzą w żądaniu jako gotowy tekst, więc podgląd i PDF zawierają ten sam opis.
    """
    datasets = _report_datasets(req, registry)
    by_id = {dataset["file_id"]: dataset for dataset in datasets}
    sections = []
    for section in req.sections:
        result = _build_section(section, registry)
        source = by_id.get(_section_file_id(section))
        # Przy jednym zbiorze nagłówek mówi wszystko; przy kilku każda sekcja wskazuje swój
        if len(datasets) > 1 and source:
            result["source"] = source
        sections.append(result)
    return {"title": req.title, "datasets": datasets, "sections": sections}


def describe_section(section, registry: DatasetRegistry, describer: ResultDescriber) -> dict:
    """
    Opis wyników jednej sekcji do sprawdzenia i poprawienia przez użytkownika przed
    umieszczeniem w raporcie. Model dostaje tylko zestawienie agregatów z facts.py.

    Raises:
        AppError: sekcji nie da się przeliczyć (np. nieznana kolumna) albo model nie odpowiedział
        polars.exceptions.PolarsError: błąd przetwarzania danych sekcji
    """
    result = SECTION_BUILDERS[section.type](section, registry)
    text = describer.describe(result["heading"], result["facts"])
    return {"text": text, "model": describer.model_name}
