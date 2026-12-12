from fastapi import APIRouter, Depends

from app.dependencies import get_dashboard_store
from app.schemas.dashboards import (
    DashboardCreateRequest,
    DashboardUpdateRequest,
    SavedChartCreateRequest,
    SavedChartUpdateRequest,
)
from app.services.dashboards.store import DashboardStore

router = APIRouter(tags=["dashboards"])


@router.get("/api/dashboards")
def list_dashboards(store: DashboardStore = Depends(get_dashboard_store)):
    return {"status": "success", "dashboards": store.list_dashboards()}


@router.post("/api/dashboards")
def create_or_save_dashboard(
    req: DashboardCreateRequest,
    store: DashboardStore = Depends(get_dashboard_store),
):
    return {"status": "success", "dashboard": store.save_dashboard(req)}


@router.get("/api/dashboards/{dashboard_id}")
def get_dashboard(
    dashboard_id: str,
    store: DashboardStore = Depends(get_dashboard_store),
):
    return {"status": "success", "dashboard": store.get_dashboard(dashboard_id)}


@router.put("/api/dashboards/{dashboard_id}")
def update_dashboard(
    dashboard_id: str,
    req: DashboardUpdateRequest,
    store: DashboardStore = Depends(get_dashboard_store),
):
    return {
        "status": "success",
        "dashboard": store.update_dashboard(dashboard_id, req),
    }


@router.delete("/api/dashboards/{dashboard_id}")
def delete_dashboard(
    dashboard_id: str,
    store: DashboardStore = Depends(get_dashboard_store),
):
    store.delete_dashboard(dashboard_id)
    return {"status": "success", "deleted_id": dashboard_id}


@router.get("/api/charts")
def list_saved_charts(store: DashboardStore = Depends(get_dashboard_store)):
    return {"status": "success", "charts": store.list_charts()}


@router.post("/api/charts")
def save_chart(
    req: SavedChartCreateRequest,
    store: DashboardStore = Depends(get_dashboard_store),
):
    return {"status": "success", "chart": store.save_chart(req)}


@router.get("/api/charts/{chart_id}")
def get_saved_chart(
    chart_id: str,
    store: DashboardStore = Depends(get_dashboard_store),
):
    return {"status": "success", "chart": store.get_chart(chart_id)}


@router.put("/api/charts/{chart_id}")
def update_saved_chart(
    chart_id: str,
    req: SavedChartUpdateRequest,
    store: DashboardStore = Depends(get_dashboard_store),
):
    return {"status": "success", "chart": store.update_chart(chart_id, req)}


@router.delete("/api/charts/{chart_id}")
def delete_saved_chart(
    chart_id: str,
    store: DashboardStore = Depends(get_dashboard_store),
):
    store.delete_chart(chart_id)
    return {"status": "success", "deleted_id": chart_id}
