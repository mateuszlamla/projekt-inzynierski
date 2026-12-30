from pydantic import BaseModel


class AddStepRequest(BaseModel):
    file_id: str
    step_type: str  # drop_nulls, fill_null, drop_duplicates, filter, cast
    params: dict


class UpdateStepRequest(BaseModel):
    file_id: str
    params: dict


class Operation(BaseModel):
    type: str  # filter, drop_duplicates, drop_nulls, fill_null, cast, join
    params: dict = {}


class TransformRequest(BaseModel):
    operation: Operation
    source_ids: list[str]
    target_id: str | None = None  # przelicz istniejący zbiór zamiast tworzyć nowy
    # Zbiory pozostałych węzłów planszy; potrzebne, gdy target_id trzeba skopiować
    canvas_ids: list[str] = []
