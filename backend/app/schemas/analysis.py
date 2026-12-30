from typing import Annotated, Literal

from pydantic import BaseModel, Field


class DescriptiveStatsRequest(BaseModel):
    file_id: str
    columns: list[str] | None = None  # None: wszystkie kolumny


class LinearRegressionRequest(BaseModel):
    file_id: str
    x_col: str
    y_col: str


class CorrelationRequest(BaseModel):
    file_id: str
    columns: list[str] | None = None  # None: wszystkie kolumny liczbowe
    method: Literal["pearson", "spearman"] = "pearson"


class GroupValuesRequest(BaseModel):
    file_id: str
    column: str


class IndependentTTestRequest(BaseModel):
    variant: Literal["independent"]
    file_id: str
    value_col: str
    group_col: str
    # Bez wskazania grup kolumna group_col musi mieć dokładnie dwie wartości
    group_a: str | None = None
    group_b: str | None = None


class PairedTTestRequest(BaseModel):
    variant: Literal["paired"]
    file_id: str
    col_a: str
    col_b: str


TTestRequest = Annotated[
    IndependentTTestRequest | PairedTTestRequest, Field(discriminator="variant")
]


class ChiSquareRequest(BaseModel):
    file_id: str
    col_a: str
    col_b: str


class OutliersRequest(BaseModel):
    file_id: str
    columns: list[str] | None = None  # None: wszystkie kolumny liczbowe
    method: Literal["iqr", "zscore"] = "iqr"
    # Mnożnik IQR albo liczba odchyleń standardowych; None: 1,5 dla IQR i 3 dla z-score
    threshold: float | None = Field(default=None, gt=0, le=100)


class KMeansRequest(BaseModel):
    file_id: str
    columns: list[str] | None = None  # None: wszystkie kolumny liczbowe
    k: int | None = Field(default=None, ge=2, le=10)  # None: dobór według silhouette
    standardize: bool = True


class PCARequest(BaseModel):
    file_id: str
    columns: list[str] | None = None  # None: wszystkie kolumny liczbowe
    components: int | None = Field(default=None, ge=1, le=10)  # None: do 80% zmienności
    standardize: bool = True
