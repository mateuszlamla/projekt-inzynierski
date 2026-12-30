from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.dependencies import get_pipeline_store, get_registry
from app.schemas.datasets import AddStepRequest, TransformRequest, UpdateStepRequest
from app.services.datasets.registry import DatasetRegistry
from app.services.pipelines.store import PipelineStore

router = APIRouter(prefix="/data/pipeline", tags=["pipeline"])


@router.post("/add")
def add_pipeline_step(
    req: AddStepRequest,
    registry: DatasetRegistry = Depends(get_registry),
    settings: Settings = Depends(get_settings),
):
    manager = registry.get(req.file_id)
    manager.add_step(step_type=req.step_type, params=req.params)
    registry.rebuild_dependents(manager.file_id)
    return manager.get_preview(offset=0, limit=settings.preview_limit)


@router.post("/undo")
def undo_pipeline_step(
    file_id: str,
    registry: DatasetRegistry = Depends(get_registry),
    settings: Settings = Depends(get_settings),
):
    manager = registry.get(file_id)
    manager.undo_last_step()
    registry.rebuild_dependents(manager.file_id)
    return manager.get_preview(offset=0, limit=settings.preview_limit)


@router.put("/steps/{step_id}")
def update_pipeline_step(
    step_id: str,
    req: UpdateStepRequest,
    registry: DatasetRegistry = Depends(get_registry),
    settings: Settings = Depends(get_settings),
):
    manager = registry.get(req.file_id)
    manager.update_step(step_id, req.params)
    registry.rebuild_dependents(manager.file_id)
    return manager.get_preview(offset=0, limit=settings.preview_limit)


@router.delete("/steps/{step_id}")
def delete_pipeline_step(
    step_id: str,
    file_id: str,
    registry: DatasetRegistry = Depends(get_registry),
    settings: Settings = Depends(get_settings),
):
    manager = registry.get(file_id)
    manager.remove_step(step_id)
    registry.rebuild_dependents(manager.file_id)
    return manager.get_preview(offset=0, limit=settings.preview_limit)


@router.post("/transform")
def transform(
    req: TransformRequest,
    registry: DatasetRegistry = Depends(get_registry),
    store: PipelineStore = Depends(get_pipeline_store),
):
    manager, replaced = registry.transform_keeping(
        req.operation.model_dump(),
        req.source_ids,
        req.target_id,
        keep_ids=store.referenced_file_ids(),
        canvas_ids=req.canvas_ids,
    )
    return {**manager.summary(), "replaced": replaced}


@router.get("/code")
def pipeline_code(file_id: str, registry: DatasetRegistry = Depends(get_registry)):
    return registry.code_for(file_id)
