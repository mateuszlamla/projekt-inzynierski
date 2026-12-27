from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

BrandFont = Literal["dejavu-sans", "dejavu-serif", "lato", "open-sans", "roboto"]
# Kolor trafia do CSS raportu, więc dopuszczamy tylko pełny zapis #rrggbb
HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$", to_lower=True)]


class BrandUpdateRequest(BaseModel):
    """Pominięte pola zostają bez zmian. Pusta nazwa usuwa ją z raportu."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    primary_color: HexColor | None = None
    font: BrandFont | None = None


class BrandResponse(BaseModel):
    name: str
    primary_color: str
    font: BrandFont
    # Adres logo zmienia się po każdej podmianie, żeby przeglądarka nie pokazała starego; None: brak
    logo_url: str | None


class FontOption(BaseModel):
    value: BrandFont
    label: str


class BrandProfileResponse(BaseModel):
    status: Literal["success"] = "success"
    brand: BrandResponse
    fonts: list[FontOption]
