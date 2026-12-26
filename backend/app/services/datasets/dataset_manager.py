import os
import shutil
import uuid
from typing import BinaryIO

import polars as pl

from app.exceptions import InvalidRequestError
from app.services.datasets.steps import TYPE_MAP, apply_step

SUPPORTED_SOURCE_TYPES = ("csv", "json")
COPY_CHUNK_SIZE = 1024 * 1024


def _apply_type_overrides(lf: pl.LazyFrame, type_overrides: dict | None) -> pl.LazyFrame:
    if not type_overrides:
        return lf
    columns = lf.collect_schema().names()
    cast_exprs = [
        pl.col(col).cast(TYPE_MAP[dtype], strict=False)
        for col, dtype in type_overrides.items()
        if dtype in TYPE_MAP and col in columns
    ]
    return lf.with_columns(cast_exprs) if cast_exprs else lf


class DatasetManager:
    """
    Jeden wgrany zbiór danych: plik Parquet na dysku i lista kroków czyszczenia,
    które są nakładane leniwie przy każdym odczycie.
    """

    def __init__(self, file_name: str, source_type: str, storage_dir: str):
        self.file_id = file_name
        self.filename = file_name
        self.source_type = source_type
        self.storage_dir = storage_dir
        self.parquet_path = os.path.join(storage_dir, f"{self.filename}.parquet")

        self.rows_count: int = 0
        self.columns: dict[str, str] = {}
        self.pipeline_steps: list[dict] = []

    def load_file(self, source: bytes | BinaryIO, type_overrides: dict | None = None):
        """
        Zapisuje wgrany plik na dysk kawałkami i konwertuje go do Parquet.
        CSV jest przetwarzany strumieniowo, więc nie musi mieścić się w pamięci.
        """
        if self.source_type not in SUPPORTED_SOURCE_TYPES:
            raise InvalidRequestError(
                f"Nieobsługiwany format pliku '.{self.source_type}'. Wybierz plik CSV lub JSON."
            )

        os.makedirs(self.storage_dir, exist_ok=True)
        # Pliki robocze mają unikalne nazwy, a gotowy Parquet podmieniamy na końcu:
        # nieudane wgranie nie niszczy wcześniejszej wersji zbioru
        temp_base = os.path.join(self.storage_dir, f".upload-{uuid.uuid4().hex}")
        raw_path = f"{temp_base}.{self.source_type}"
        temp_parquet = f"{temp_base}.parquet"

        try:
            with open(raw_path, "wb") as raw:
                if isinstance(source, bytes):
                    raw.write(source)
                else:
                    shutil.copyfileobj(source, raw, COPY_CHUNK_SIZE)

            if self.source_type == "csv":
                self._csv_to_parquet(raw_path, temp_parquet, type_overrides)
            else:
                # Zwykłego JSON nie da się czytać strumieniowo
                df = pl.read_json(raw_path)
                _apply_type_overrides(df.lazy(), type_overrides).collect().write_parquet(
                    temp_parquet
                )

            os.replace(temp_parquet, self.parquet_path)
        finally:
            for path in (raw_path, temp_parquet):
                if os.path.exists(path):
                    os.remove(path)

        self._refresh_metadata()

    @staticmethod
    def _csv_to_parquet(csv_path: str, parquet_path: str, type_overrides: dict | None):
        def convert(**options):
            lf = pl.scan_csv(csv_path, **options)
            _apply_type_overrides(lf, type_overrides).sink_parquet(parquet_path)

        try:
            # Szybka ścieżka: typy z pierwszych wierszy, błąd zamiast cichego gubienia
            convert(infer_schema_length=10000)
        except pl.exceptions.ComputeError:
            # Dalej w pliku jest wartość niepasująca do typu (np. 2.5 w kolumnie
            # liczb całkowitych), więc wyznaczamy typy z całego pliku
            convert(infer_schema_length=None, ignore_errors=True)

    def get_lazy_frame(self) -> pl.LazyFrame:
        lf = pl.scan_parquet(self.parquet_path)
        for step in self.pipeline_steps:
            if step.get("enabled", True):
                lf = apply_step(lf, step)
        return lf

    def add_step(self, step_type: str, params: dict):
        self.pipeline_steps.append(
            {
                "step_id": str(uuid.uuid4())[:8],
                "type": step_type,
                "enabled": True,
                "params": params,
            }
        )
        self._refresh_metadata()

    def undo_last_step(self):
        if self.pipeline_steps:
            self.pipeline_steps.pop()
            self._refresh_metadata()

    def get_preview(self, offset: int = 0, limit: int = 50) -> dict:
        lf = self.get_lazy_frame()
        df_page = lf.slice(offset, limit).collect()
        return {
            "file_id": self.filename,
            "total_rows": self.rows_count,
            "columns": list(self.columns.keys()),
            "column_types": self.columns,
            "steps": self.pipeline_steps,
            "data": df_page.to_dicts(),
        }

    def get_profile(self) -> dict:
        df = self.get_lazy_frame().collect()
        profile = {}
        for col in df.columns:
            s = df[col]
            profile[col] = {
                "dtype": str(s.dtype),
                "null_count": s.null_count(),
                "unique_count": s.n_unique(),
                "min": s.min() if s.dtype.is_numeric() else None,
                "max": s.max() if s.dtype.is_numeric() else None,
            }
        return profile

    def _refresh_metadata(self):
        lf = self.get_lazy_frame()
        schema = lf.collect_schema()
        self.columns = {col: str(dtype) for col, dtype in schema.items()}
        self.rows_count = lf.select(pl.len()).collect().item()
