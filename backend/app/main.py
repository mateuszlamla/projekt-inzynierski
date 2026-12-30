from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.exceptions import register_exception_handlers
from app.routers import (
    analysis,
    brand,
    charts,
    dashboards,
    datasets,
    pipeline,
    pipelines,
    reports,
    sandbox,
)

app = FastAPI(title="DataFlow Builder", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    # Frontend czyta z tego nagłówka nazwę pobieranego pliku PDF
    expose_headers=["Content-Disposition"],
)
register_exception_handlers(app)

app.include_router(datasets.router)
app.include_router(pipeline.router)
app.include_router(pipelines.router)
app.include_router(charts.router)
app.include_router(analysis.router)
app.include_router(reports.router)
app.include_router(sandbox.router)
app.include_router(dashboards.router)
app.include_router(brand.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
