import json
import math
import os
import shutil
import uuid
from typing import BinaryIO

import polars as pl

from app.exceptions import InvalidRequestError, ResourceNotFoundError
from app.services.datasets.importers import (
    CHUNK_SIZE,
    SUPPORTED_SOURCE_TYPES,
    CsvOptions,
    convert_to_parquet,
)
from app.services.datasets.steps import apply_step, validate_step

# Większe liczby całkowite przeglądarka zaokrągliłaby przy odczycie JSON
MAX_SAFE_INTEGER = 2**53 - 1


def _json_safe(value):
    """NaN, nieskończoność i bardzo duże liczby całkowite idą jako tekst."""
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, int) and abs(value) > MAX_SAFE_INTEGER:
        return str(value)
    return value


class DatasetManager:
    """
    Jeden wgrany zbiór danych: plik Parquet na dysku, lista kroków czyszczenia
    nakładanych leniwie przy odczycie oraz plik JSON z opisem, dzięki któremu
    zbiór przetrwa restart serwera.
    """

    def __init__(self, file_id: str, file_name: str, storage_dir: str):
        self.file_id = file_id
        self.file_name = file_name
        self.storage_dir = storage_dir
        self.parquet_path = os.path.join(storage_dir, f"{file_id}.parquet")
        self.metadata_path = os.path.join(storage_dir, f"{file_id}.json")

        self.rows_count: int = 0
        self.columns: dict[str, str] = {}
        self.pipeline_steps: list[dict] = []
        self.warnings: list[str] = []
        # Dla zbioru pochodnego: {"operation": {...}, "sources": [file_id, ...]}
        self.recipe: dict | None = None

    def load_file(self, source: bytes | BinaryIO, options: CsvOptions | None = None):
        """Zapisuje wgrany plik na dysk kawałkami i konwertuje go do Parquet."""
        source_type = self.file_name.rsplit(".", 1)[-1].lower()
        if source_type not in SUPPORTED_SOURCE_TYPES:
            raise InvalidRequestError(
                f"Nieobsługiwany format pliku '.{source_type}'. Wybierz plik CSV, JSON lub NDJSON."
            )

        os.makedirs(self.storage_dir, exist_ok=True)
        # Katalog roboczy na plik źródłowy i pośredni; znika także po błędzie
        work_dir = os.path.join(self.storage_dir, f".upload-{self.file_id}")
        os.makedirs(work_dir)
        try:
            raw_path = os.path.join(work_dir, f"raw.{source_type}")
            with open(raw_path, "wb") as raw:
                if isinstance(source, bytes):
                    raw.write(source)
                else:
                    shutil.copyfileobj(source, raw, CHUNK_SIZE)

            temp_parquet = os.path.join(work_dir, "data.parquet")
            self.warnings = convert_to_parquet(
                source_type, raw_path, temp_parquet, options or CsvOptions()
            )
            os.replace(temp_parquet, self.parquet_path)
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

        self._refresh_metadata()
        self.save()

    def write_result(self, lf: pl.LazyFrame):
        """Zapisuje wynik transformacji; poprzednia wersja znika dopiero po sukcesie."""
        os.makedirs(self.storage_dir, exist_ok=True)
        temp_parquet = os.path.join(self.storage_dir, f".{self.file_id}.tmp")
        try:
            lf.sink_parquet(temp_parquet)
            os.replace(temp_parquet, self.parquet_path)
        finally:
            if os.path.exists(temp_parquet):
                os.remove(temp_parquet)
        # Kroki dopisane do starej wersji nie dotyczą nowego wyniku
        self.pipeline_steps = []
        self._refresh_metadata()

    @classmethod
    def restore(cls, file_id: str, storage_dir: str) -> "DatasetManager":
        """Odtwarza zbiór zapisany przed restartem serwera."""
        manager = cls(file_id, file_id, storage_dir)
        if os.path.exists(manager.metadata_path):
            with open(manager.metadata_path, encoding="utf-8") as f:
                saved = json.load(f)
            manager.file_name = saved["file_name"]
            manager.rows_count = saved["rows_count"]
            manager.columns = saved["columns"]
            manager.pipeline_steps = saved["steps"]
            manager.warnings = saved["warnings"]
            manager.recipe = saved.get("recipe")
        else:
            # Pliki sprzed wprowadzenia opisu: identyfikatorem była nazwa pliku
            manager._refresh_metadata()
        return manager

    def save(self):
        temp_path = f"{self.metadata_path}.tmp"
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "file_name": self.file_name,
                    "rows_count": self.rows_count,
                    "columns": self.columns,
                    "steps": self.pipeline_steps,
                    "warnings": self.warnings,
                    "recipe": self.recipe,
                },
                f,
                ensure_ascii=False,
            )
        os.replace(temp_path, self.metadata_path)

    def get_lazy_frame(self) -> pl.LazyFrame:
        lf = pl.scan_parquet(self.parquet_path, glob=False)
        for step in self.pipeline_steps:
            if step.get("enabled", True):
                lf = apply_step(lf, step)
        return lf

    def add_step(self, step_type: str, params: dict):
        step = {
            "step_id": str(uuid.uuid4())[:8],
            "type": step_type,
            "enabled": True,
            "params": params,
        }
        # Krok trafia na listę dopiero, gdy da się go wykonać na danych
        step = validate_step(self.get_lazy_frame(), step)
        self._replace_steps([*self.pipeline_steps, step])

    def update_step(self, step_id: str, params: dict):
        index = self._step_index(step_id)
        steps = list(self.pipeline_steps)
        steps[index] = {**steps[index], "params": params}
        self._replace_steps(steps)

    def remove_step(self, step_id: str):
        index = self._step_index(step_id)
        self._replace_steps(self.pipeline_steps[:index] + self.pipeline_steps[index + 1 :])

    def _step_index(self, step_id: str) -> int:
        for index, step in enumerate(self.pipeline_steps):
            if step["step_id"] == step_id:
                return index
        raise ResourceNotFoundError(f"Nie ma kroku '{step_id}'.")

    def _replace_steps(self, steps: list[dict]):
        """Sprawdza cały ciąg kroków i zapisuje go tylko, gdy każdy da się wykonać."""
        lf = pl.scan_parquet(self.parquet_path, glob=False)
        checked = []
        for step in steps:
            if step.get("enabled", True):
                step = validate_step(lf, step)
                lf = apply_step(lf, step)
            checked.append(step)
        self.pipeline_steps = checked
        self._refresh_metadata()
        self.save()

    def undo_last_step(self):
        if self.pipeline_steps:
            self.pipeline_steps.pop()
            self._refresh_metadata()
            self.save()

    def get_preview(self, offset: int = 0, limit: int = 50) -> dict:
        df_page = self.get_lazy_frame().slice(offset, limit).collect()
        return {
            **self.summary(),
            "total_rows": self.rows_count,
            "steps": self.pipeline_steps,
            "data": [_json_safe(row) for row in df_page.to_dicts()],
        }

    def summary(self) -> dict:
        return {
            "file_id": self.file_id,
            "file_name": self.file_name,
            "columns": list(self.columns.keys()),
            "column_types": self.columns,
            "rows_count": self.rows_count,
            "sources": self.recipe["sources"] if self.recipe else [],
            "warnings": self.warnings,
        }

    def get_profile(self) -> dict:
        """Statystyki kolumn liczone leniwie, po jednej kolumnie naraz."""
        lf = self.get_lazy_frame()
        profile = {}
        for name, dtype in lf.collect_schema().items():
            column = pl.col(name)
            exprs = [
                column.null_count().alias("null_count"),
                column.n_unique().alias("unique_count"),
            ]
            if dtype.is_numeric():
                exprs += [column.min().alias("min"), column.max().alias("max")]
            stats = lf.select(exprs).collect(engine="streaming").row(0, named=True)
            profile[name] = _json_safe({"dtype": str(dtype), "min": None, "max": None, **stats})
        return profile

    def _refresh_metadata(self):
        lf = self.get_lazy_frame()
        schema = lf.collect_schema()
        self.columns = {col: str(dtype) for col, dtype in schema.items()}
        self.rows_count = lf.select(pl.len()).collect().item()
