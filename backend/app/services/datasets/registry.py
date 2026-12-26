import logging
import os
import uuid
from typing import BinaryIO

import polars as pl

from app.exceptions import DatasetNotFoundError
from app.services.datasets.dataset_manager import DatasetManager
from app.services.datasets.importers import CsvOptions

logger = logging.getLogger(__name__)


class DatasetRegistry:
    """
    Zbiory danych dostępne po file_id (UUID nadawanym przy wgraniu). Przy starcie
    odtwarza zbiory zapisane w katalogu storage.
    """

    def __init__(self, storage_dir: str):
        self.storage_dir = storage_dir
        self._managers: dict[str, DatasetManager] = {}
        self._restore()

    def _restore(self):
        if not os.path.isdir(self.storage_dir):
            return
        paths = [
            os.path.join(self.storage_dir, name)
            for name in os.listdir(self.storage_dir)
            if name.endswith(".parquet") and not name.startswith(".")
        ]
        for path in sorted(paths, key=os.path.getmtime):
            file_id = os.path.basename(path).removesuffix(".parquet")
            try:
                self._managers[file_id] = DatasetManager.restore(file_id, self.storage_dir)
            except Exception:
                # Jeden uszkodzony zbiór nie może blokować startu pozostałych
                logger.warning("Nie udało się odtworzyć zbioru %s", file_id, exc_info=True)

    def load(
        self, file_name: str, content: bytes | BinaryIO, options: CsvOptions | None = None
    ) -> DatasetManager:
        # Nazwa służy tylko do wyświetlania; ścieżki na dysku powstają z file_id
        display_name = file_name.replace("\\", "/").rsplit("/", 1)[-1]
        manager = DatasetManager(self._new_id(display_name), display_name, self.storage_dir)
        manager.load_file(content, options)
        self._managers[manager.file_id] = manager
        return manager

    def _new_id(self, file_name: str) -> str:
        return uuid.uuid4().hex

    def get(self, file_id: str) -> DatasetManager:
        manager = self._managers.get(file_id)
        if manager is None:
            raise DatasetNotFoundError(f"Plik '{file_id}' nie został znaleziony.")
        return manager

    def get_lazy_frame(self, file_id: str) -> pl.LazyFrame:
        """Dane po krokach czyszczenia."""
        return self.get(file_id).get_lazy_frame()

    def list_datasets(self) -> list[dict]:
        return [manager.summary() for manager in self._managers.values()]
