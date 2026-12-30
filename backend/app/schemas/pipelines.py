from typing import Any

from pydantic import BaseModel, Field


class PipelineGraph(BaseModel):
    """
    Zawartość planszy. Węzły i połączenia mają kształt nadawany przez frontend;
    version pozwoli zmienić format bez psucia starych zapisów.
    """

    version: int = 1
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    edges: list[dict[str, Any]] = Field(default_factory=list)
    view: dict[str, Any] = Field(default_factory=dict)


class PipelineSaveRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120, pattern=r"\S")
    graph: PipelineGraph
