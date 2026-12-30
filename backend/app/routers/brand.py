from fastapi import APIRouter, Depends, File, Response, UploadFile

from app.constants.fonts import BRAND_FONTS
from app.dependencies import get_brand_store
from app.exceptions import ResourceNotFoundError
from app.schemas.brand import BrandProfileResponse, BrandUpdateRequest
from app.services.brand.logo import MAX_LOGO_BYTES, validate_logo
from app.services.brand.store import Brand, BrandStore

router = APIRouter(prefix="/api/brand", tags=["brand"])


def _profile(brand: Brand) -> dict:
    version = "".join(c for c in brand.updated_at if c.isdigit())
    return {
        "brand": {
            "name": brand.name,
            "primary_color": brand.primary_color or None,
            "font": brand.font or None,
            "report_primary_color": brand.report_primary_color or None,
            "report_font": brand.report_font or None,
            "logo_url": f"/api/brand/logo?v={version}" if brand.logo else None,
        },
        "fonts": [{"value": key, "label": font["label"]} for key, font in BRAND_FONTS.items()],
    }


@router.get("", response_model=BrandProfileResponse)
def get_brand(store: BrandStore = Depends(get_brand_store)):
    """Profil marki oraz lista czcionek do wyboru."""
    return _profile(store.get())


@router.put("", response_model=BrandProfileResponse)
def update_brand(req: BrandUpdateRequest, store: BrandStore = Depends(get_brand_store)):
    changes = {field: value or "" for field, value in req.model_dump(exclude_unset=True).items()}
    return _profile(store.update(**changes))


@router.delete("", response_model=BrandProfileResponse)
def reset_brand(store: BrandStore = Depends(get_brand_store)):
    """Przywraca domyślny wygląd i usuwa logo."""
    return _profile(store.reset())


@router.get("/logo", response_class=Response)
def get_logo(store: BrandStore = Depends(get_brand_store)):
    brand = store.get()
    if brand.logo is None:
        raise ResourceNotFoundError("Profil marki nie ma logo.")
    return Response(
        content=brand.logo,
        media_type=brand.logo_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.put("/logo", response_model=BrandProfileResponse)
def upload_logo(file: UploadFile = File(...), store: BrandStore = Depends(get_brand_store)):
    """Logo w formacie PNG lub JPG, do 1 MB."""
    # Jeden bajt ponad limit wystarczy, żeby odrzucić za duży plik bez czytania całości
    content = file.file.read(MAX_LOGO_BYTES + 1)
    return _profile(store.update(logo_type=validate_logo(content), logo=content))


@router.delete("/logo", response_model=BrandProfileResponse)
def delete_logo(store: BrandStore = Depends(get_brand_store)):
    return _profile(store.update(logo=None, logo_type=None))
