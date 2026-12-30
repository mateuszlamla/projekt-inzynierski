from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

BrandFont = Literal["dejavu-sans", "dejavu-serif", "lato", "open-sans", "roboto"]
# Kolor trafia do CSS raportu, więc dopuszczamy tylko pełny zapis #rrggbb
HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$", to_lower=True)]


class BrandUpdateRequest(BaseModel):
    """
    Pominięte pola zostają bez zmian. Pusta nazwa oraz kolor lub czcionka równe null
    przywracają wartość domyślną.
    """

    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    primary_color: HexColor | None = None
    font: BrandFont | None = None
    report_primary_color: HexColor | None = None
    report_font: BrandFont | None = None


class BrandResponse(BaseModel):
    name: str
    # Kolor i czcionka aplikacji oraz raportu są niezależne. None: wartość domyślna
    primary_color: str | None
    font: BrandFont | None
    report_primary_color: str | None
    report_font: BrandFont | None
    # Adres logo zmienia się po każdej podmianie, żeby przeglądarka nie pokazała starego; None: brak
    logo_url: str | None


class FontOption(BaseModel):
    value: BrandFont
    label: str


class BrandProfileResponse(BaseModel):
    status: Literal["success"] = "success"
    brand: BrandResponse
    fonts: list[FontOption]
