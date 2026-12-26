import os
import uuid

from fastapi import APIRouter, Depends

from app.config import get_settings
from app.dependencies import get_registry
from app.exceptions import DatasetNotFoundError
from app.schemas.sandbox import SandboxRunRequest, SandboxRunResponse
from app.services.datasets.registry import DatasetRegistry, safe_file_name
from app.services.sandbox.executor import execute_code_in_sandbox

router = APIRouter(tags=["sandbox"])


@router.post("/api/sandbox/run", response_model=SandboxRunResponse)
async def run_sandbox_script(
    req: SandboxRunRequest,
    registry: DatasetRegistry = Depends(get_registry),
) -> SandboxRunResponse:
    dataset_path: str | None = None
    temp_parquet_path: str | None = None

    try:
        if req.file_id and req.file_id.strip():
            try:
                manager = registry.get(req.file_id)
                has_active_steps = any(step.get("enabled", True) for step in manager.pipeline_steps)
                if has_active_steps:
                    settings = get_settings()
                    staging_dir = os.path.abspath(
                        os.path.join(settings.storage_dir, "..", "sandbox_inputs")
                    )
                    os.makedirs(staging_dir, exist_ok=True)
                    temp_parquet_path = os.path.join(
                        staging_dir, f"cleaned_{uuid.uuid4().hex[:12]}.parquet"
                    )
                    manager.get_lazy_frame().sink_parquet(temp_parquet_path)
                    dataset_path = temp_parquet_path
                else:
                    dataset_path = manager.parquet_path
            except DatasetNotFoundError:
                fallback = os.path.join(registry.storage_dir, f"{req.file_id}.parquet")
                if req.file_id == safe_file_name(req.file_id) and os.path.exists(fallback):
                    dataset_path = fallback
                else:
                    raise

        res = await execute_code_in_sandbox(
            code=req.code,
            dataset_path=dataset_path,
        )
    finally:
        if temp_parquet_path and os.path.exists(temp_parquet_path):
            try:
                os.remove(temp_parquet_path)
            except OSError:
                pass

    return SandboxRunResponse(
        stdout=res.stdout,
        stderr=res.stderr,
        chart_data=res.chart_data,
        table_data=res.table_data,
        output_objects=res.output_objects,
        execution_time_ms=res.execution_time_ms,
        exit_code=res.exit_code,
        timed_out=res.timed_out,
    )
