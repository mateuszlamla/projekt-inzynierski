from typing import Any, Literal

from pydantic import BaseModel, Field

TileType = Literal["chart", "kpi", "sandbox_chart"]


class GridLayoutItem(BaseModel):
    i: str
    x: int = 0
    y: int = 0
    w: int = 6
    h: int = 4
    minW: int | None = 2
    minH: int | None = 2


class DashboardTile(BaseModel):
    id: str
    type: TileType = "chart"
    title: str = ""
    file_id: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)


class DashboardCreateRequest(BaseModel):
    id: str | None = None
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""
    file_id: str | None = None
    layout: list[GridLayoutItem] = Field(default_factory=list)
    tiles: list[DashboardTile] = Field(default_factory=list)
    global_filters: list[dict[str, Any]] = Field(default_factory=list)


class DashboardUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    file_id: str | None = None
    layout: list[GridLayoutItem] | None = None
    tiles: list[DashboardTile] | None = None
    global_filters: list[dict[str, Any]] | None = None


class SavedChartCreateRequest(BaseModel):
    id: str | None = None
    name: str = Field(..., min_length=1, max_length=120)
    file_id: str | None = None
    spec: dict[str, Any] = Field(default_factory=dict)


class SavedChartUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    file_id: str | None = None
    spec: dict[str, Any] | None = None
