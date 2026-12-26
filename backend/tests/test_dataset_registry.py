import io
import os

import polars as pl
import pytest

from app.exceptions import DatasetNotFoundError, InvalidRequestError
from app.services.datasets.registry import DatasetRegistry
from tests.conftest import SALES_CSV


def test_load_and_get(registry):
    manager = registry.load("sprzedaz.csv", SALES_CSV)

    assert registry.get("sprzedaz.csv") is manager
    assert manager.rows_count == 4
    assert manager.columns["sprzedaz"] == "Int64"


def test_lazy_frame_includes_pipeline_steps(registry):
    manager = registry.load("sprzedaz.csv", SALES_CSV)
    manager.add_step("drop_nulls", {"columns": ["sprzedaz"]})

    assert registry.get_lazy_frame("sprzedaz.csv").collect().height == 3


def test_lazy_frame_falls_back_to_parquet_after_restart(registry):
    registry.load("sprzedaz.csv", SALES_CSV)
    # Nowy rejestr na tym samym katalogu udaje restart serwera
    restarted = DatasetRegistry(registry.storage_dir)

    assert restarted.get_lazy_frame("sprzedaz.csv").collect().height == 4
    with pytest.raises(DatasetNotFoundError):
        restarted.get("sprzedaz.csv")


def test_unknown_dataset(registry):
    with pytest.raises(DatasetNotFoundError):
        registry.get("brak.csv")
    with pytest.raises(DatasetNotFoundError):
        registry.get_lazy_frame("brak.csv")


def test_unsupported_format(registry):
    with pytest.raises(InvalidRequestError):
        registry.load("dane.xlsx", b"")


def test_load_from_file_object_leaves_no_temp_files(registry):
    manager = registry.load("sprzedaz.csv", io.BytesIO(SALES_CSV))

    assert manager.rows_count == 4
    assert os.listdir(registry.storage_dir) == ["sprzedaz.csv.parquet"]


def test_value_after_inference_window_is_not_lost(registry):
    content = b"x\n" + b"1\n" * 20000 + b"2.5\n"

    manager = registry.load("late.csv", content)

    assert manager.columns["x"] == "Float64"
    assert manager.get_profile()["x"]["null_count"] == 0
    assert manager.get_profile()["x"]["max"] == 2.5


def test_failed_upload_keeps_previous_version(registry):
    registry.load("sprzedaz.csv", SALES_CSV)

    with pytest.raises(pl.exceptions.PolarsError):
        registry.load("sprzedaz.csv", b"")

    assert registry.get_lazy_frame("sprzedaz.csv").collect().height == 4
    assert os.listdir(registry.storage_dir) == ["sprzedaz.csv.parquet"]


@pytest.mark.parametrize(
    ("file_name", "file_id"),
    [
        ("../../wyjscie.csv", "wyjscie.csv"),
        ("C:\\dane\\wyjscie.csv", "wyjscie.csv"),
        ("dane[1].csv", "dane_1_.csv"),
        ("zbiór o'hary.csv", "zbiór o_hary.csv"),
    ],
)
def test_file_name_is_sanitized(registry, file_name, file_id):
    manager = registry.load(file_name, SALES_CSV)

    assert manager.file_id == file_id
    assert manager.rows_count == 4
    assert os.listdir(registry.storage_dir) == [f"{file_id}.parquet"]
