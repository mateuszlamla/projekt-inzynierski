import io
import os

import polars as pl
import pytest

from app.exceptions import DatasetNotFoundError, InvalidRequestError
from app.services.datasets.importers import CsvOptions
from app.services.datasets.registry import DatasetRegistry
from tests.conftest import SALES_CSV


@pytest.fixture
def registry(tmp_path) -> DatasetRegistry:
    # Prawdziwy rejestr z losowymi identyfikatorami
    return DatasetRegistry(str(tmp_path / "datasets"))


def test_load_and_get(registry):
    manager = registry.load("sprzedaz.csv", SALES_CSV)

    assert registry.get(manager.file_id) is manager
    assert manager.file_name == "sprzedaz.csv"
    assert manager.rows_count == 4
    assert manager.columns["sprzedaz"] == "Int64"


def test_same_name_does_not_overwrite(registry):
    first = registry.load("sprzedaz.csv", SALES_CSV)
    second = registry.load("sprzedaz.csv", b"a\n1\n")

    assert first.file_id != second.file_id
    assert registry.get_lazy_frame(first.file_id).collect().height == 4
    assert registry.get_lazy_frame(second.file_id).collect().height == 1


def test_lazy_frame_includes_pipeline_steps(registry):
    manager = registry.load("sprzedaz.csv", SALES_CSV)
    manager.add_step("drop_nulls", {"columns": ["sprzedaz"]})

    assert registry.get_lazy_frame(manager.file_id).collect().height == 3


def test_datasets_and_steps_survive_restart(registry):
    manager = registry.load("sprzedaz.csv", SALES_CSV)
    manager.add_step("drop_nulls", {"columns": ["sprzedaz"]})

    restored = DatasetRegistry(registry.storage_dir).get(manager.file_id)

    assert restored.summary() == manager.summary()
    assert restored.get_preview()["total_rows"] == 3


def test_restores_parquet_saved_without_metadata(registry):
    os.makedirs(registry.storage_dir)
    pl.DataFrame({"a": [1, 2]}).write_parquet(
        os.path.join(registry.storage_dir, "stary.csv.parquet")
    )

    restored = DatasetRegistry(registry.storage_dir).get("stary.csv")

    assert restored.file_name == "stary.csv"
    assert restored.rows_count == 2


def test_unknown_dataset(registry):
    with pytest.raises(DatasetNotFoundError):
        registry.get("brak.csv")
    with pytest.raises(DatasetNotFoundError):
        registry.get_lazy_frame("../brak")


def test_unsupported_format(registry):
    with pytest.raises(InvalidRequestError):
        registry.load("dane.xlsx", b"")


def test_load_from_file_object_leaves_no_temp_files(registry):
    manager = registry.load("sprzedaz.csv", io.BytesIO(SALES_CSV))

    assert manager.rows_count == 4
    assert sorted(os.listdir(registry.storage_dir)) == [
        f"{manager.file_id}.json",
        f"{manager.file_id}.parquet",
    ]


def test_failed_upload_leaves_nothing_behind(registry):
    with pytest.raises(pl.exceptions.PolarsError):
        registry.load("pusty.csv", b"")

    assert os.listdir(registry.storage_dir) == []
    assert registry.list_datasets() == []


def test_directories_are_removed_from_display_name(registry):
    manager = registry.load("../../dane/wyjscie.csv", SALES_CSV)

    assert manager.file_name == "wyjscie.csv"
    assert os.path.dirname(manager.parquet_path) == registry.storage_dir


def test_value_after_inference_window_is_not_lost(registry):
    manager = registry.load("late.csv", b"x\n" + b"1\n" * 20000 + b"2.5\n")

    assert manager.columns["x"] == "Float64"
    assert manager.get_profile()["x"]["null_count"] == 0
    assert manager.get_profile()["x"]["max"] == 2.5


@pytest.mark.parametrize("encoding", ["cp1250", "utf-8-sig"])
def test_polish_excel_csv(registry, encoding):
    content = "miasto;kwota\nŁódź;12,5\nGdańsk;7\n".encode(encoding)

    manager = registry.load("excel.csv", content)

    assert manager.columns == {"miasto": "String", "kwota": "Float64"}
    assert manager.get_preview()["data"][0] == {"miasto": "Łódź", "kwota": 12.5}


def test_wrong_encoding_is_reported(registry):
    with pytest.raises(InvalidRequestError, match="UTF-8"):
        registry.load("a.csv", "ą\n1\n".encode("cp1250"), CsvOptions(encoding="utf-8"))


def test_chosen_separator_wins(registry):
    manager = registry.load("a.csv", b"a;b,c\n1;2,3\n", CsvOptions(separator=";"))

    assert list(manager.columns) == ["a", "b,c"]


def test_warns_about_non_numeric_values(registry):
    content = b"x\n" + b"1\n" * 30 + b"brak\n"

    manager = registry.load("a.csv", content)

    assert manager.columns["x"] == "String"
    assert manager.warnings == [
        "Kolumna 'x' jest tekstowa, bo 1 wartości nie da się odczytać jako liczby."
    ]


def test_warns_about_rows_with_extra_fields(registry):
    manager = registry.load("a.csv", b"a,b\n1,2\n3,4,5\n")

    assert manager.rows_count == 2
    assert "za dużą liczbą pól: 1" in manager.warnings[0]


@pytest.mark.parametrize(
    ("file_name", "content"),
    [
        ("a.json", b'[{"a": 1, "b": "x"}, {"a": 2, "b": "y"}]'),
        ("a.json", b'{"a": 1, "b": "x"}\n{"a": 2, "b": "y"}\n'),
        ("a.ndjson", b'{"a": 1, "b": "x"}\n{"a": 2, "b": "y"}\n'),
        ("a.jsonl", b'{"a": 1, "b": "x"}\n{"a": 2, "b": "y"}\n'),
    ],
)
def test_json_and_ndjson(registry, file_name, content):
    manager = registry.load(file_name, content)

    assert manager.columns == {"a": "Int64", "b": "String"}
    assert manager.rows_count == 2


def test_ndjson_late_float_is_not_lost(registry):
    content = b'{"x": 1}\n' * 20000 + b'{"x": 2.5}\n'

    manager = registry.load("a.ndjson", content)

    assert manager.get_profile()["x"]["max"] == 2.5
    assert manager.get_profile()["x"]["null_count"] == 0


@pytest.mark.parametrize(
    ("step_type", "params"),
    [
        ("nieznany", {}),
        ("filter", {"column": "sprzedaz", "operator": "gt", "value": "abc"}),
        ("filter", {"column": "brak", "operator": "eq", "value": 1}),
        ("filter", {"column": "region", "operator": "gt", "value": 5}),
        ("filter", {"column": "sprzedaz", "operator": "??", "value": 1}),
        ("fill_null", {"column": "sprzedaz"}),
        ("cast", {"column": "sprzedaz", "target_type": "Zly"}),
        ("drop_nulls", {"columns": ["brak"]}),
    ],
)
def test_invalid_step_is_rejected_and_not_saved(registry, step_type, params):
    manager = registry.load("sprzedaz.csv", SALES_CSV)

    with pytest.raises(InvalidRequestError):
        manager.add_step(step_type, params)

    assert manager.pipeline_steps == []
    assert manager.get_preview()["total_rows"] == 4
