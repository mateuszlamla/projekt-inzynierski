"""
Zwięzłe zestawienia wyników sekcji dla modelu językowego. Zawierają wyłącznie agregaty
(statystyki, wartości wykresu, wynik regresji), nigdy surowe wiersze danych.

Liczby są już zapisane po polsku (format_number, jak w tabelach raportu), więc model
przepisuje je w tej samej postaci zamiast formatować każdą po swojemu.
"""

import numpy as np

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


def unified_chart_facts(
    chart_type: str,
    x_col: str,
    y_col: str,
    payload: dict,
    aggregation: str | None = None,
    group_col: str | None = None,
) -> dict:
    """
    Zestawienie wyłącznie agregatów (nigdy surowych wierszy!) dla wszystkich typów wykresów
    obsługiwanych przez zunifikowany renderer (`scatter`, `pie`, `heatmap`, `box`, wieloseryjne).
    """
    ct = (chart_type or "bar").lower()
    series = payload.get("series")
    cats = payload.get("x") or []
    vals = payload.get("y") or []

    if ct == "pie":
        return chart_facts(
            "kołowy",
            x_col,
            y_col,
            [str(c) for c in cats[:10]],
            [float(v) for v in vals[:10]],
            aggregation=aggregation,
            count_key="liczba_wycinkow",
        )

    if ct == "heatmap":
        hm = payload.get("heatmap") or {}
        hx = hm.get("x") or []
        hy = hm.get("y") or []
        hz = hm.get("z") or []
        cells = [
            {"x": str(hx[xi]), "y": str(hy[yi]), "wartosc": float(hz[yi][xi])}
            for yi in range(len(hy))
            for xi in range(len(hx))
        ]
        facts: dict = {
            "typ_wykresu": "mapa ciepła",
            "os_x": x_col,
            "os_y": hm.get("y_axis_label") or group_col or y_col,
            "miara": hm.get("value_label") or aggregation or "Liczność",
            "liczba_komorek": len(cells),
        }
        if cells:
            facts["minimum"] = min(cells, key=lambda c: c["wartosc"])
            facts["maksimum"] = max(cells, key=lambda c: c["wartosc"])
            facts["komorki"] = sorted(cells, key=lambda c: c["wartosc"], reverse=True)[
                :MAX_CHART_POINTS
            ]
        return polish_numbers(facts)

    if ct == "box":
        buckets: dict[str, list[float]] = {}
        if series:
            for s in series:
                for cx, cy in zip(s["x"], s["y"], strict=False):
                    buckets.setdefault(f"{cx} ({s['name']})", []).append(float(cy))
        else:
            for cx, cy in zip(cats, vals, strict=False):
                buckets.setdefault(str(cx), []).append(float(cy))
        groups = []
        for name, arr_list in list(buckets.items())[:MAX_CHART_POINTS]:
            arr = np.asarray(arr_list, dtype=np.float64)
            q1, med, q3 = np.percentile(arr, [25, 50, 75])
            groups.append(
                {
                    "grupa": name,
                    "liczba_obserwacji": int(len(arr)),
                    "minimum": float(np.min(arr)),
                    "q1": float(q1),
                    "mediana": float(med),
                    "q3": float(q3),
                    "maksimum": float(np.max(arr)),
                }
            )
        return polish_numbers(
            {
                "typ_wykresu": "pudełkowy",
                "os_x": x_col,
                "os_y": y_col,
                "liczba_grup": len(groups),
                "rozklady_grup": groups,
            }
        )

    if ct == "scatter":
        num_pairs = [
            (float(xv), float(yv))
            for xv, yv in zip(cats, vals, strict=False)
            if isinstance(xv, (int, float)) and not isinstance(xv, bool)
        ]
        scatter_facts: dict = {
            "typ_wykresu": "punktowy",
            "os_x": x_col,
            "os_y": y_col,
            "liczba_obserwacji": len(vals),
        }
        if group_col and series:
            scatter_facts["kolumna_grupujaca"] = group_col
            scatter_facts["serie"] = [
                {
                    "nazwa": s["name"],
                    "liczba_punktow": len(s["y"]),
                    "srednia_y": float(np.mean(s["y"])) if s["y"] else 0.0,
                }
                for s in series[:MAX_CHART_POINTS]
            ]
        if num_pairs:
            xs = np.asarray([p[0] for p in num_pairs], dtype=np.float64)
            ys = np.asarray([p[1] for p in num_pairs], dtype=np.float64)
            scatter_facts["zakres_x"] = {"min": float(np.min(xs)), "max": float(np.max(xs))}
            scatter_facts["zakres_y"] = {"min": float(np.min(ys)), "max": float(np.max(ys))}
            if len(xs) >= 2 and float(np.std(xs)) > 0 and float(np.std(ys)) > 0:
                scatter_facts["korelacja_pearsona"] = float(np.corrcoef(xs, ys)[0, 1])
        return polish_numbers(scatter_facts)

    # Wieloseryjny bar lub line
    if series:
        return polish_numbers(
            {
                "typ_wykresu": "liniowy" if ct == "line" else "słupkowy",
                "os_x": x_col,
                "os_y": y_col,
                "kolumna_serii": group_col,
                "agregacja": aggregation,
                "liczba_serii": len(series),
                "serie": [
                    {
                        "nazwa": s["name"],
                        "liczba_punktow": len(s["y"]),
                        "suma": float(sum(s["y"])),
                        "minimum": min(s["y"]) if s["y"] else 0.0,
                        "maksimum": max(s["y"]) if s["y"] else 0.0,
                    }
                    for s in series[:MAX_CHART_POINTS]
                ],
            }
        )

    return chart_facts(
        "liniowy" if ct == "line" else "słupkowy",
        x_col,
        y_col,
        [str(c) for c in cats],
        [float(v) for v in vals],
        aggregation=aggregation,
        evenly_sampled=(ct == "line"),
        count_key="liczba_punktow" if ct == "line" else "liczba_slupkow",
    )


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
