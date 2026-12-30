import base64
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from app.config import get_settings
from app.constants.fonts import BRAND_FONTS
from app.services.brand.colors import readable_on_white
from app.services.brand.store import Brand
from app.services.formatting import format_number

TEMPLATES_DIR = Path(__file__).parent / "templates"
# Wygląd raportu bez ustawionej marki
DEFAULT_COLOR = "#0f766e"
DEFAULT_FONT = "dejavu-sans"

_env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=select_autoescape(["html"]),
)
_env.filters["number"] = format_number


def _brand_context(brand: Brand) -> dict:
    color = brand.report_primary_color or DEFAULT_COLOR
    logo = None
    if brand.logo:
        # Logo w treści dokumentu: raport nie zależy od adresu serwera ani od późniejszych zmian
        logo = f"data:{brand.logo_type};base64,{base64.b64encode(brand.logo).decode('ascii')}"
    return {
        "name": brand.name,
        "logo": logo,
        "color": color,
        "text_color": readable_on_white(color),
        # Stała z kodu, bez danych użytkownika; bez Markup cudzysłowy zmieniłyby się w encje HTML
        "font": Markup(BRAND_FONTS[brand.report_font or DEFAULT_FONT]["css"]),
    }


def render_report_html(
    report: dict, generated_at: datetime | None = None, brand: Brand | None = None
) -> str:
    """
    Raport jako dokument HTML z CSS do druku, gotowy do podglądu lub zamiany na PDF.
    `report` to wynik build_report: tytuł, podsumowanie zbioru i sekcje.
    Bez podanej marki raport ma wygląd domyślny.
    """
    generated_at = generated_at or datetime.now(ZoneInfo(get_settings().report_timezone))
    return _env.get_template("report.html").render(
        **report,
        brand=_brand_context(brand or Brand()),
        generated_at=generated_at.strftime("%d.%m.%Y %H:%M"),
    )
