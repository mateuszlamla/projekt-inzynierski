from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse, Response

from app.dependencies import get_brand_store, get_describer, get_registry
from app.schemas.reports import AiDescriptionRequest, AiDescriptionResponse, ReportRequest
from app.services.ai.base import ResultDescriber
from app.services.brand.store import BrandStore
from app.services.datasets.registry import DatasetRegistry
from app.services.reports.builder import build_report, describe_section
from app.services.reports.pdf import attachment_header, html_to_pdf
from app.services.reports.renderer import render_report_html

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.post("/preview", response_class=HTMLResponse)
def preview_report(
    req: ReportRequest,
    registry: DatasetRegistry = Depends(get_registry),
    brands: BrandStore = Depends(get_brand_store),
):
    """Ten sam raport co PDF, jako HTML do szybkiego podglądu w przeglądarce."""
    return HTMLResponse(render_report_html(build_report(req, registry), brand=brands.get()))


@router.post("/pdf")
def generate_report_pdf(
    req: ReportRequest,
    registry: DatasetRegistry = Depends(get_registry),
    brands: BrandStore = Depends(get_brand_store),
):
    pdf = html_to_pdf(render_report_html(build_report(req, registry), brand=brands.get()))
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": attachment_header(req.title)},
    )


@router.post("/ai-description", response_model=AiDescriptionResponse)
def generate_ai_description(
    req: AiDescriptionRequest,
    registry: DatasetRegistry = Depends(get_registry),
    describer: ResultDescriber = Depends(get_describer),
):
    """
    Opis wyników jednej sekcji wygenerowany przez model językowy (konfiguracja LLM_*).
    Frontend pokazuje go do poprawienia i wysyła w żądaniu raportu jako gotowy tekst.
    Błąd modelu zwraca 503 z komunikatem, błąd danych sekcji 404 lub 422.
    """
    return describe_section(req.section, registry, describer)
