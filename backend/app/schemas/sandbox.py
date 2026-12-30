from typing import Any

from pydantic import BaseModel, Field

MAX_SANDBOX_CODE_LENGTH = 100_000


class SandboxRunRequest(BaseModel):
    code: str = Field(min_length=1, max_length=MAX_SANDBOX_CODE_LENGTH)
    file_id: str | None = Field(default=None, max_length=500)


class SandboxRunResponse(BaseModel):
    stdout: str
    stderr: str
    chart_data: Any | None = None
    table_data: dict[str, Any] | None = None
    output_objects: list[dict[str, Any]] = []
    execution_time_ms: int
    exit_code: int = 0
    timed_out: bool = False
