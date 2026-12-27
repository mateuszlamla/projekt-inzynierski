"""
Zwięzłe zestawienia wyników sekcji dla modelu językowego. Zawierają wyłącznie agregaty
(statystyki, wartości wykresu, wynik regresji), nigdy surowe wiersze danych.

Liczby są już zapisane po polsku (format_number, jak w tabelach raportu), więc model
przepisuje je w tej samej postaci zamiast formatować każdą po swojemu.
"""

from app.services.formatting import format_number

# Tyle punktów wykresu trafia do modelu; dłuższe serie są skracane, żeby prompt był krótki
MAX_CHART_POINTS = 30
# Średnia lub mediana z mniejszej liczby wierszy jest oznaczana jako niepewna
MIN_RELIABLE_ROWS = 5
# Tyle niepewnych słupków wymieniamy z nazwy
MAX_LISTED_BARS = 10


def polish_numbers(value):
    """Liczby w zagnieżdżonych słownikach i listach zamienione na tekst w polskim zapisie."""
    if isinstance(value, dict):
        return {key: polish_numbers(v) for key, v in value.items()}
    if isinstance(value, list):
        return [polish_numbers(v) for v in value]
    if isinstance(value, int | float) and not isinstance(value, bool):
        return format_number(value)
    return value


def small_groups_warning(x: list, rows: list[int]) -> str | None:
    """Zastrzeżenie do słupków, które pokazują średnią lub medianę z kilku wierszy."""
    small = [(xv, n) for xv, n in zip(x, rows, strict=True) if n < MIN_RELIABLE_ROWS]
    if not small:
        return None
    listed = ", ".join(f"{xv} (wierszy: {n})" for xv, n in small[:MAX_LISTED_BARS])
    more = f" i {len(small) - MAX_LISTED_BARS} innych" if len(small) > MAX_LISTED_BARS else ""
    return (
        f"Mniej niż {MIN_RELIABLE_ROWS} wierszy mają słupki: {listed}{more}. "
        "Ich wartości mogą być przypadkowe."
    )


def chart_facts(
    chart_type: str,
    x_col: str,
    y_col: str,
    x: list,
    y: list,
    aggregation: str | None = None,
    evenly_sampled: bool = False,
    count_key: str = "liczba_punktow",
    rows: list[int] | None = None,
    warn_small_groups: bool = False,
) -> dict:
    """
    Wartości wykresu. Gdy punktów jest więcej niż MAX_CHART_POINTS, wykres słupkowy podaje
    pierwsze kategorie w kolejności z wykresu, a liniowy punkty wybrane równomiernie
    (żeby zachować przebieg). Minimum i maksimum są podawane zawsze.

    rows to liczba wierszy danych, z których powstał każdy punkt.
    """
    points = [{"x": xv, "y": yv} for xv, yv in zip(x, y, strict=True)]
    if rows is not None:
        for point, n in zip(points, rows, strict=True):
            point["liczba_wierszy"] = n
    facts = {"typ_wykresu": chart_type, "os_x": x_col, "os_y": y_col}
    if aggregation:
        # Pełne zdanie zamiast samej nazwy funkcji: model nie łączy jej z liczbą punktów
        facts["wartosci_na_osi_y"] = f"{aggregation} kolumny {y_col} dla każdej wartości {x_col}"
    facts[count_key] = len(points)
    if not points:
        return facts

    if rows is not None and warn_small_groups and (warning := small_groups_warning(x, rows)):
        facts["zastrzezenia"] = [warning]
    facts["minimum"] = min(points, key=lambda p: p["y"])
    facts["maksimum"] = max(points, key=lambda p: p["y"])
    if len(points) <= MAX_CHART_POINTS:
        facts["punkty"] = points
    elif evenly_sampled:
        step = (len(points) - 1) / (MAX_CHART_POINTS - 1)
        facts["punkty_wybrane_rownomiernie"] = [
            points[round(i * step)] for i in range(MAX_CHART_POINTS)
        ]
    else:
        facts[f"pierwsze_{MAX_CHART_POINTS}_punktow"] = points[:MAX_CHART_POINTS]
    return polish_numbers(facts)


def descriptive_facts(result: dict) -> dict:
    return polish_numbers(
        {
            "liczba_wierszy": result["rows_count"],
            "kolumny_liczbowe": result["numeric"],
            "kolumny_kategoryczne": result["categorical"],
            "interpretacja": result["interpretation"],
        }
    )


def analysis_facts(result: dict) -> dict:
    """Metryki, tabele i interpretacja analizy; wartości są już sformatowane po polsku."""
    return {
        **{m["label"]: m["value"] for m in result["metrics"]},
        "tabele": [
            {
                "tytul": t["title"],
                "wiersze": [dict(zip(t["headers"], row, strict=True)) for row in t["rows"]],
            }
            for t in result["tables"]
        ],
        "interpretacja": result["interpretation"],
        "zastrzezenia": result["warnings"],
    }
