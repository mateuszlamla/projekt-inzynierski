from fastapi import APIRouter, Depends

from app.dependencies import get_pipeline_store
from app.schemas.pipelines import PipelineSaveRequest
from app.services.pipelines.store import PipelineStore

router = APIRouter(prefix="/api/pipelines", tags=["pipelines"])


@router.get("")
def list_pipelines(store: PipelineStore = Depends(get_pipeline_store)):
    return {"pipelines": store.list_pipelines()}


@router.post("")
def create_pipeline(req: PipelineSaveRequest, store: PipelineStore = Depends(get_pipeline_store)):
    return {"pipeline": store.create(req)}


@router.get("/{pipeline_id}")
def get_pipeline(pipeline_id: str, store: PipelineStore = Depends(get_pipeline_store)):
    return {"pipeline": store.get(pipeline_id)}


@router.put("/{pipeline_id}")
def update_pipeline(
    pipeline_id: str,
    req: PipelineSaveRequest,
    store: PipelineStore = Depends(get_pipeline_store),
):
    return {"pipeline": store.update(pipeline_id, req)}


@router.delete("/{pipeline_id}")
def delete_pipeline(pipeline_id: str, store: PipelineStore = Depends(get_pipeline_store)):
    store.delete(pipeline_id)
    return {"deleted_id": pipeline_id}
