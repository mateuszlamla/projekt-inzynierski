import logging
import os
import uuid
from typing import BinaryIO

import polars as pl

from app.exceptions import AppError, DatasetNotFoundError, InvalidRequestError
from app.services.datasets import transforms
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

    def transform(
        self, operation: dict, source_ids: list[str], target_id: str | None = None
    ) -> DatasetManager:
        """
        Tworzy zbiór pochodny albo przelicza istniejący (target_id), razem ze
        wszystkim, co od niego zależy.
        """
        sources = [self.get(source_id) for source_id in source_ids]
        target = self._managers.get(target_id) if target_id else None
        if target is not None:
            if target.recipe is None:
                raise InvalidRequestError("Nie można nadpisać wgranego pliku.")
            if any(self._depends_on(source_id, target.file_id) for source_id in source_ids):
                raise InvalidRequestError("Zbiór nie może zależeć od samego siebie.")
        else:
            file_id = self._new_id(f"{operation['type']}-{len(self._managers)}")
            target = DatasetManager(file_id, file_id, self.storage_dir)

        self._compute(target, operation, sources)
        self._managers[target.file_id] = target
        self.rebuild_dependents(target.file_id)
        return target

    def transform_keeping(
        self,
        operation: dict,
        source_ids: list[str],
        target_id: str | None,
        keep_ids: set[str],
        canvas_ids: list[str],
    ) -> tuple[DatasetManager, dict[str, str]]:
        """
        Jak transform, ale nie nadpisuje zbiorów, na których opierają się zapisane
        potoki (keep_ids). Zamiast tego tworzy nowy zbiór i kopie zależnych od niego
        zbiorów z planszy (canvas_ids). Zwraca też zamiany {stary file_id: nowy}.
        """
        kept = target_id in self._managers and any(
            self._depends_on(keep_id, target_id) for keep_id in keep_ids
        )
        if not kept:
            return self.transform(operation, source_ids, target_id), {}
        if any(self._depends_on(source_id, target_id) for source_id in source_ids):
            raise InvalidRequestError("Zbiór nie może zależeć od samego siebie.")

        target = self.transform(operation, source_ids)
        replaced = {target_id: target.file_id}
        # Od najpłytszych, żeby każdy zbiór dostał już podmienione źródła
        for child_id in sorted(set(canvas_ids) & set(self._managers), key=self._depth):
            recipe = self._managers[child_id].recipe
            if child_id in replaced or not recipe or not replaced.keys() & set(recipe["sources"]):
                continue
            try:
                sources = [replaced.get(s, s) for s in recipe["sources"]]
                replaced[child_id] = self.transform(recipe["operation"], sources).file_id
            except AppError:
                # Kopii nie da się policzyć: węzeł poprosi o ponowne „Zastosuj”
                logger.warning("Nie skopiowano zbioru %s", child_id, exc_info=True)
        return target, replaced

    def _depth(self, file_id: str) -> int:
        manager = self._managers.get(file_id)
        if manager is None or not manager.recipe:
            return 0
        return 1 + max(self._depth(s) for s in manager.recipe["sources"])

    def _compute(self, target: DatasetManager, operation: dict, sources: list[DatasetManager]):
        frames = [source.get_lazy_frame() for source in sources]
        result, operation = transforms.build(operation, frames)
        try:
            target.write_result(result)
        except pl.exceptions.PolarsError as exc:
            raise InvalidRequestError(f"Nie można wykonać operacji: {exc}") from exc
        label = transforms.OPERATION_LABELS[operation["type"]]
        target.file_name = f"{sources[0].file_name} → {label}"
        target.recipe = {"operation": operation, "sources": [s.file_id for s in sources]}
        target.warnings = transforms.cast_warnings(operation, frames[0], target.get_lazy_frame())
        target.save()

    def rebuild_dependents(self, file_id: str):
        """Przelicza zbiory pochodne po zmianie źródła."""
        for child in list(self._managers.values()):
            if not child.recipe or file_id not in child.recipe["sources"]:
                continue
            try:
                sources = [self.get(source_id) for source_id in child.recipe["sources"]]
                self._compute(child, child.recipe["operation"], sources)
            except AppError as exc:
                # Stare dane zostają, a użytkownik dostaje informację dlaczego
                child.warnings = [f"Nie przeliczono po zmianie źródła: {exc.message}"]
                child.save()
                continue
            self.rebuild_dependents(child.file_id)

    def _depends_on(self, file_id: str, ancestor_id: str) -> bool:
        if file_id == ancestor_id:
            return True
        manager = self._managers.get(file_id)
        if manager is None or not manager.recipe:
            return False
        return any(self._depends_on(s, ancestor_id) for s in manager.recipe["sources"])

    def code_for(self, file_id: str) -> dict:
        """
        Kod Polars odtwarzający zbiór. `root_id` to wgrany plik, na którym kod
        uruchomi się w Sandboxie (None, gdy potrzebne są dwa pliki).
        """
        uses_join = False

        def lines(current_id: str) -> tuple[list[str], str]:
            nonlocal uses_join
            manager = self.get(current_id)
            if not manager.recipe:
                code, root = [], current_id
            else:
                operation, sources = manager.recipe["operation"], manager.recipe["sources"]
                code, root = lines(sources[0])
                if operation["type"] == "join":
                    uses_join = True
                    right_code, right_root = lines(sources[1])
                    code = [
                        *self._load_lines("right", right_root, right_code),
                        *code,
                    ]
                code = [*code, transforms.operation_code(operation)]
            return [*code, *(transforms.operation_code(s) for s in manager.pipeline_steps)], root

        body, root_id = lines(file_id)
        if uses_join:
            header = ["import polars as pl", "", *self._load_lines("lf", root_id, [])]
        else:
            header = ["import polars as pl", "", "# `lf` to leniwa ramka wybranego zbioru"]
        code = "\n".join([*header, *body, "", "result = lf.head(50).collect()", "print(result)"])
        return {"code": code, "root_id": None if uses_join else root_id}

    def _load_lines(self, variable: str, root_id: str, steps: list[str]) -> list[str]:
        name = self.get(root_id).file_name
        path = f"{self.storage_dir}/{root_id}.parquet".replace("\\", "/")
        renamed = [s.replace("lf = lf.", f"{variable} = {variable}.", 1) for s in steps]
        return [f"# {name}", f"{variable} = pl.scan_parquet({path!r})", *renamed]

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
