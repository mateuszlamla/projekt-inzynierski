from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from app.dependencies import get_registry
from app.services.datasets.importers import CsvOptions
from app.services.datasets.registry import DatasetRegistry

router = APIRouter(tags=["datasets"])


# Nazwy z formularza na znaki; "auto" (brak) oznacza wykrycie z pliku
SEPARATOR_CHOICES = {"comma": ",", "semicolon": ";", "tab": "\t"}


@router.post("/upload-csv")
def upload_csv(
    file: UploadFile = File(...),
    separator: Literal["auto", "comma", "semicolon", "tab"] = Form("auto"),
    encoding: Literal["auto", "utf-8", "cp1250"] = Form("auto"),
    registry: DatasetRegistry = Depends(get_registry),
):
    options = CsvOptions(
        separator=SEPARATOR_CHOICES.get(separator),
        encoding=None if encoding == "auto" else encoding,
    )
    # Zwykłe def: FastAPI uruchamia je w puli wątków, więc długa konwersja
    # nie blokuje innych żądań. file.file to plik tymczasowy, nie bufor w pamięci
    manager = registry.load(file.filename, file.file, options)
    return {"status": "success", **manager.summary()}


@router.get("/data/view")
def view_data(
    file_id: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=1000),
    registry: DatasetRegistry = Depends(get_registry),
):
    return registry.get(file_id).get_preview(offset=offset, limit=limit)


@router.get("/data/profile")
def profile_data(file_id: str, registry: DatasetRegistry = Depends(get_registry)):
    return registry.get(file_id).get_profile()


@router.get("/datasets")
def list_datasets(registry: DatasetRegistry = Depends(get_registry)):
    return {"datasets": registry.list_datasets()}
