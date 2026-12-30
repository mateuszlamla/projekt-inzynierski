from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.analysis import (
    ChiSquareRequest,
    CorrelationRequest,
    DescriptiveStatsRequest,
    KMeansRequest,
    LinearRegressionRequest,
    OutliersRequest,
    PCARequest,
    TTestRequest,
)
from app.schemas.charts import BarChartRequest, ChartRenderRequest, LineChartRequest

ReportTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
SectionHeading = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class TextSection(BaseModel):
    type: Literal["text"]
    heading: SectionHeading | None = None
    content: str = Field(max_length=20_000)


# Sekcje z wynikami mają w polu request te same parametry co odpowiadające im endpointy,
# więc frontend przekazuje żądanie zapisane w węźle potoku bez przekształceń


AiDescriptionText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5_000)
]


class AiDescription(BaseModel):
    """
    Opis wyników sekcji: wygenerowany przez POST /api/reports/ai-description, sprawdzony
    i ewentualnie poprawiony przez użytkownika. Raport tylko go wyświetla, nie woła modelu.
    """

    text: AiDescriptionText
    # Model, który wygenerował opis; pokazywany w raporcie obok tekstu
    model: str | None = Field(default=None, max_length=200)
    # Użytkownik zmienił tekst po wygenerowaniu
    edited: bool = False


class ResultSection(BaseModel):
    heading: SectionHeading | None = None
    ai_description: AiDescription | None = None


class BarChartSection(ResultSection):
    type: Literal["bar_chart"]
    request: BarChartRequest


class LineChartSection(ResultSection):
    type: Literal["line_chart"]
    request: LineChartRequest


class ChartSection(ResultSection):
    type: Literal["chart"]
    request: ChartRenderRequest


class DescriptiveSection(ResultSection):
    type: Literal["descriptive"]
    request: DescriptiveStatsRequest


class RegressionSection(ResultSection):
    type: Literal["regression"]
    request: LinearRegressionRequest


class CorrelationSection(ResultSection):
    type: Literal["correlation"]
    request: CorrelationRequest


class TTestSection(ResultSection):
    type: Literal["t_test"]
    request: TTestRequest


class ChiSquareSection(ResultSection):
    type: Literal["chi_square"]
    request: ChiSquareRequest


class OutliersSection(ResultSection):
    type: Literal["outliers"]
    request: OutliersRequest


class KMeansSection(ResultSection):
    type: Literal["kmeans"]
    request: KMeansRequest


class PCASection(ResultSection):
    type: Literal["pca"]
    request: PCARequest


ReportSection = Annotated[
    TextSection
    | BarChartSection
    | LineChartSection
    | ChartSection
    | DescriptiveSection
    | RegressionSection
    | CorrelationSection
    | TTestSection
    | ChiSquareSection
    | OutliersSection
    | KMeansSection
    | PCASection,
    Field(discriminator="type"),
]


ResultReportSection = Annotated[
    BarChartSection
    | LineChartSection
    | ChartSection
    | DescriptiveSection
    | RegressionSection
    | CorrelationSection
    | TTestSection
    | ChiSquareSection
    | OutliersSection
    | KMeansSection
    | PCASection,
    Field(discriminator="type"),
]


class AiDescriptionRequest(BaseModel):
    # Sekcja z wynikami w tej samej postaci co w ReportRequest
    section: ResultReportSection


class AiDescriptionResponse(BaseModel):
    text: str
    model: str


class ReportRequest(BaseModel):
    title: ReportTitle = "Raport"
    # Zbiór opisany w nagłówku raportu; bez niego raport nie ma podsumowania danych
    file_id: str | None = None
    sections: list[ReportSection] = Field(default_factory=list, max_length=50)
