import pytest
from fastapi.testclient import TestClient

from app.dependencies import (
    get_brand_store,
    get_dashboard_store,
    get_pipeline_store,
    get_registry,
)
from app.main import app
from app.services.brand.store import BrandStore
from app.services.dashboards.store import DashboardStore
from app.services.datasets.registry import DatasetRegistry
from app.services.pipelines.store import PipelineStore

SALES_CSV = (
    "region,produkt,sprzedaz,ilosc\n"
    "Kraków,A,100,10\n"
    "Warszawa,B,,5\n"
    "Kraków,B,300,30\n"
    "Gdańsk,A,200,20\n"
).encode()


class NameAsIdRegistry(DatasetRegistry):
    """W testach API identyfikatorem jest nazwa pliku, żeby żądania były czytelne."""

    def _new_id(self, file_name: str) -> str:
        return file_name


@pytest.fixture
def registry(tmp_path) -> DatasetRegistry:
    # Każdy test ma własny katalog na pliki Parquet
    return NameAsIdRegistry(str(tmp_path / "datasets"))


@pytest.fixture
def dashboard_store(tmp_path) -> DashboardStore:
    return DashboardStore(str(tmp_path / "test_app.db"))


@pytest.fixture
def brand_store(tmp_path) -> BrandStore:
    return BrandStore(str(tmp_path / "test_app.db"))


@pytest.fixture
def pipeline_store(tmp_path) -> PipelineStore:
    return PipelineStore(str(tmp_path / "test_app.db"))


@pytest.fixture
def client(registry, dashboard_store, brand_store, pipeline_store):
    app.dependency_overrides[get_registry] = lambda: registry
    app.dependency_overrides[get_dashboard_store] = lambda: dashboard_store
    app.dependency_overrides[get_brand_store] = lambda: brand_store
    app.dependency_overrides[get_pipeline_store] = lambda: pipeline_store
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def upload(client):
    """Wgrywa plik przez API i zwraca odpowiedź jako słownik."""

    def _upload(content: bytes = SALES_CSV, file_name: str = "sprzedaz.csv") -> dict:
        res = client.post("/upload-csv", files={"file": (file_name, content, "text/csv")})
        assert res.status_code == 200, res.text
        return res.json()

    return _upload
