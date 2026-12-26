import polars as pl
import pytest

from app.exceptions import InvalidRequestError
from app.services.datasets.registry import DatasetRegistry

PEOPLE = "id,miasto,wiek\n1,Łódź,20\n2,Gdańsk,\n3,Łódź,40\n3,Łódź,40\n".encode()
CITIES = "miasto,region\nŁódź,centrum\nKraków,południe\n".encode()


@pytest.fixture
def registry(tmp_path) -> DatasetRegistry:
    return DatasetRegistry(str(tmp_path / "datasets"))


@pytest.fixture
def people(registry):
    return registry.load("ludzie.csv", PEOPLE)


def rows(registry, manager) -> list[dict]:
    return registry.get_lazy_frame(manager.file_id).collect().to_dicts()


def run(registry, source, kind, **params):
    return registry.transform({"type": kind, "params": params}, [source.file_id])


@pytest.mark.parametrize(
    ("operator", "column", "value", "expected"),
    [
        ("eq", "miasto", "Gdańsk", [2]),
        ("neq", "miasto", "Łódź", [2]),
        ("gt", "wiek", "20", [3, 3]),
        ("gte", "wiek", "20", [1, 3, 3]),
        ("lt", "wiek", "40", [1]),
        ("lte", "wiek", "39,5", [1]),
        ("contains", "miasto", "dań", [2]),
        ("in", "id", "1; 2", [1, 2]),
        ("not_in", "id", "1; 2", [3, 3]),
        ("is_null", "wiek", None, [2]),
        ("not_null", "wiek", None, [1, 3, 3]),
    ],
)
def test_filter_operators(registry, people, operator, column, value, expected):
    result = run(registry, people, "filter", column=column, operator=operator, value=value)

    assert [row["id"] for row in rows(registry, result)] == expected


def test_derived_dataset_leaves_source_untouched(registry, people):
    result = run(registry, people, "drop_duplicates")

    assert result.file_id != people.file_id
    assert result.rows_count == 3
    assert people.rows_count == 4
    assert result.summary()["sources"] == [people.file_id]
    assert result.file_name == "ludzie.csv → bez duplikatów"


def test_drop_nulls(registry, people):
    assert run(registry, people, "drop_nulls", columns=["wiek"]).rows_count == 3


@pytest.mark.parametrize(
    ("strategy", "value", "expected"),
    [("constant", "7", 7), ("median", None, 40), ("mode", None, 40)],
)
def test_fill_null(registry, people, strategy, value, expected):
    result = run(registry, people, "fill_null", column="wiek", strategy=strategy, value=value)

    assert rows(registry, result)[1]["wiek"] == expected


def test_fill_with_mean_of_text_column_is_rejected(registry, people):
    with pytest.raises(InvalidRequestError, match="nie jest liczbowa"):
        run(registry, people, "fill_null", column="miasto", strategy="mean")


def test_cast_reports_lost_values(registry, people):
    result = run(registry, people, "cast", column="miasto", target_type="Int64")

    assert result.columns["miasto"] == "Int64"
    assert result.warnings == ["Wartości, których nie dało się zamienić i są teraz puste: 4."]


@pytest.mark.parametrize(("how", "count"), [("inner", 3), ("left", 4), ("outer", 5)])
def test_join(registry, people, how, count):
    cities = registry.load("miasta.csv", CITIES)

    result = registry.transform(
        {"type": "join", "params": {"how": how, "left_on": "miasto", "right_on": "miasto"}},
        [people.file_id, cities.file_id],
    )

    assert result.rows_count == count
    assert list(result.columns) == ["id", "miasto", "wiek", "region"]


def test_join_on_different_types_is_explained(registry, people):
    cities = registry.load("miasta.csv", CITIES)

    with pytest.raises(InvalidRequestError, match="różne typy"):
        registry.transform(
            {"type": "join", "params": {"left_on": "id", "right_on": "miasto"}},
            [people.file_id, cities.file_id],
        )


def test_failed_transform_creates_nothing(registry, people):
    with pytest.raises(InvalidRequestError):
        run(registry, people, "filter", column="brak", operator="eq", value="1")

    assert len(registry.list_datasets()) == 1


def test_changing_a_node_recomputes_everything_downstream(registry, people):
    adults = run(registry, people, "filter", column="wiek", operator="gt", value="30")
    unique = run(registry, adults, "drop_duplicates")
    assert unique.rows_count == 1

    registry.transform(
        {"type": "filter", "params": {"column": "wiek", "operator": "gt", "value": "10"}},
        [people.file_id],
        target_id=adults.file_id,
    )

    assert registry.get(unique.file_id).rows_count == 2


def test_source_step_change_recomputes_derived(registry, people):
    unique = run(registry, people, "drop_duplicates")
    people.add_step("drop_nulls", {})
    registry.rebuild_dependents(people.file_id)

    assert unique.rows_count == 2


def test_cycle_and_overwriting_upload_are_rejected(registry, people):
    first = run(registry, people, "drop_nulls")
    second = run(registry, first, "drop_duplicates")
    operation = {"type": "drop_nulls", "params": {}}

    with pytest.raises(InvalidRequestError, match="samego siebie"):
        registry.transform(operation, [second.file_id], target_id=first.file_id)
    with pytest.raises(InvalidRequestError, match="nadpisać"):
        registry.transform(operation, [first.file_id], target_id=people.file_id)


def test_recipe_survives_restart(registry, people):
    result = run(registry, people, "drop_duplicates")

    restored = DatasetRegistry(registry.storage_dir)

    assert restored.get(result.file_id).summary() == result.summary()
    assert "unique" in restored.code_for(result.file_id)["code"]


def test_generated_code_gives_the_same_result(registry, people):
    step = run(registry, people, "fill_null", column="wiek", strategy="mean")
    step = run(registry, step, "filter", column="miasto", operator="in", value="Łódź")
    step = run(registry, step, "drop_duplicates")
    step = run(registry, step, "cast", column="id", target_type="String")

    generated = registry.code_for(step.file_id)
    scope = {"pl": pl, "lf": registry.get_lazy_frame(generated["root_id"])}
    exec(generated["code"], scope)

    assert generated["root_id"] == people.file_id
    assert scope["result"].to_dicts() == rows(registry, step)


def test_generated_join_code_gives_the_same_result(registry, people):
    cities = registry.load("miasta.csv", CITIES)
    joined = registry.transform(
        {"type": "join", "params": {"how": "left", "left_on": "miasto", "right_on": "miasto"}},
        [people.file_id, cities.file_id],
    )

    generated = registry.code_for(joined.file_id)
    scope: dict = {}
    exec(generated["code"], scope)

    assert generated["root_id"] is None
    assert scope["result"].to_dicts() == rows(registry, joined)


def code_result(registry, manager):
    generated = registry.code_for(manager.file_id)
    scope = {"pl": pl}
    if generated["root_id"]:
        scope["lf"] = registry.get_lazy_frame(generated["root_id"])
    exec(generated["code"], scope)
    return scope["result"].to_dicts()


def test_contains_is_plain_text_not_regex(registry):
    source = registry.load("t.csv", b"n\nB.x\nBax\n(a)\n")

    dot = run(registry, source, "filter", column="n", operator="contains", value="B.x")
    bracket = run(registry, source, "filter", column="n", operator="contains", value="(")

    assert rows(registry, dot) == [{"n": "B.x"}] == code_result(registry, dot)
    assert rows(registry, bracket) == [{"n": "(a)"}]


def test_text_column_casts_to_boolean(registry):
    source = registry.load("t.csv", "f\nTak\n nie \nmoże\n".encode())

    result = run(registry, source, "cast", column="f", target_type="Boolean")

    assert [row["f"] for row in rows(registry, result)] == [True, False, None]
    assert result.warnings
    assert code_result(registry, result) == rows(registry, result)


def test_second_join_gets_a_free_column_name(registry, people):
    other = registry.load("inne.csv", b"id,miasto\n1,A\n")
    operation = {"type": "join", "params": {"left_on": "id", "right_on": "id"}}

    first = registry.transform(operation, [people.file_id, other.file_id])
    second = registry.transform(operation, [first.file_id, other.file_id])

    assert list(second.columns) == ["id", "miasto", "wiek", "miasto_right", "miasto_right2"]
    assert code_result(registry, second) == rows(registry, second)


def test_list_with_commas_and_nan_code(registry, people):
    listed = run(registry, people, "filter", column="id", operator="in", value="1,2")
    assert listed.rows_count == 2

    numbers = registry.load("x.csv", b"x\n1.5\nNaN\n2\n")
    nan = run(registry, numbers, "filter", column="x", operator="eq", value="nan")
    assert nan.rows_count == 1
    assert len(code_result(registry, nan)) == 1
    assert run(registry, numbers, "filter", column="x", operator="in", value="2").rows_count == 1

    with pytest.raises(InvalidRequestError, match="całkowite"):
        run(registry, people, "filter", column="id", operator="in", value="1.5")


def test_filtering_nested_column_is_explained(registry):
    source = registry.load("n.json", b'[{"l":[1]},{"l":[2]}]')

    with pytest.raises(InvalidRequestError, match="listy lub obiekty"):
        run(registry, source, "filter", column="l", operator="eq", value="1")


def test_utf16_csv_is_decoded(registry):
    source = registry.load("u.csv", "imię\tkwota\nŁucja\t5\n".encode("utf-16"))

    assert rows(registry, source) == [{"imię": "Łucja", "kwota": 5}]
