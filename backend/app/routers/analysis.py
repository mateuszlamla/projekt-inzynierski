from fastapi import APIRouter, Depends

from app.dependencies import get_registry
from app.schemas.analysis import (
    ChiSquareRequest,
    CorrelationRequest,
    DescriptiveStatsRequest,
    GroupValuesRequest,
    KMeansRequest,
    LinearRegressionRequest,
    OutliersRequest,
    PCARequest,
    TTestRequest,
)
from app.services.analysis.clustering import kmeans
from app.services.analysis.correlation import correlations
from app.services.analysis.descriptive_stats import describe
from app.services.analysis.hypothesis_tests import chi_square, group_values, t_test
from app.services.analysis.outliers import find_outliers
from app.services.analysis.pca import pca
from app.services.analysis.regression import linear_regression
from app.services.datasets.registry import DatasetRegistry

router = APIRouter(tags=["analysis"])


@router.post("/analysis/descriptive")
def descriptive_statistics(
    req: DescriptiveStatsRequest, registry: DatasetRegistry = Depends(get_registry)
):
    """
    Statystyki opisowe wybranych kolumn, liczone na danych po krokach czyszczenia z potoku.
    """
    lf = registry.get_lazy_frame(req.file_id)
    return {"status": "success", "file_id": req.file_id, **describe(lf, req.columns)}


@router.post("/analysis/correlation")
def correlation_matrix(req: CorrelationRequest, registry: DatasetRegistry = Depends(get_registry)):
    """Macierz korelacji Pearsona lub Spearmana z wartościami p dla każdej pary kolumn."""
    lf = registry.get_lazy_frame(req.file_id)
    return {"status": "success", **correlations(lf, req.columns, req.method)}


@router.post("/analysis/group-values")
def column_group_values(req: GroupValuesRequest, registry: DatasetRegistry = Depends(get_registry)):
    """Wartości kolumny grupującej z licznościami, do wyboru grup w teście t."""
    return {"status": "success", **group_values(registry.get_lazy_frame(req.file_id), req.column)}


@router.post("/analysis/t-test")
def student_t_test(req: TTestRequest, registry: DatasetRegistry = Depends(get_registry)):
    """Test t-Studenta dla dwóch grup (wersja Welcha) albo dla dwóch pomiarów sparowanych."""
    return {"status": "success", **t_test(registry.get_lazy_frame(req.file_id), req)}


@router.post("/analysis/chi-square")
def chi_square_test(req: ChiSquareRequest, registry: DatasetRegistry = Depends(get_registry)):
    """Test chi-kwadrat niezależności dwóch kolumn kategorycznych."""
    lf = registry.get_lazy_frame(req.file_id)
    return {"status": "success", **chi_square(lf, req.col_a, req.col_b)}


@router.post("/analysis/outliers")
def detect_outliers(req: OutliersRequest, registry: DatasetRegistry = Depends(get_registry)):
    """Wartości odstające metodą IQR lub z-score: granice, liczba i numery wierszy."""
    lf = registry.get_lazy_frame(req.file_id)
    return {"status": "success", **find_outliers(lf, req.columns, req.method, req.threshold)}


@router.post("/analysis/kmeans")
def cluster_kmeans(req: KMeansRequest, registry: DatasetRegistry = Depends(get_registry)):
    """Klasteryzacja k-średnich: centra klastrów, silhouette i dobór liczby klastrów."""
    lf = registry.get_lazy_frame(req.file_id)
    return {"status": "success", **kmeans(lf, req.columns, req.k, req.standardize)}


@router.post("/analysis/pca")
def principal_components(req: PCARequest, registry: DatasetRegistry = Depends(get_registry)):
    """Analiza głównych składowych: wyjaśniona zmienność, ładunki i wykres składowych."""
    lf = registry.get_lazy_frame(req.file_id)
    return {"status": "success", **pca(lf, req.columns, req.components, req.standardize)}


@router.post("/ml/linear_regression")
def train_linear_regression(
    req: LinearRegressionRequest, registry: DatasetRegistry = Depends(get_registry)
):
    lf = registry.get_lazy_frame(req.file_id)
    return {"status": "success", **linear_regression(lf, req.x_col, req.y_col)}
