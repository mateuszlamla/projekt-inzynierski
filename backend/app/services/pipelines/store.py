import json
import os
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from app.exceptions import ResourceNotFoundError
from app.schemas.pipelines import PipelineSaveRequest


class PipelineStore:
    """Zapisane potoki w SQLite. Cała plansza to jeden dokument JSON."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pipelines (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    graph_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def list_pipelines(self) -> list[dict[str, Any]]:
        """Lista bez zawartości plansz: z wykresami potrafią być duże."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, updated_at FROM pipelines ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def get(self, pipeline_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pipeline_id,)).fetchone()
        if row is None:
            raise ResourceNotFoundError(f"Potok '{pipeline_id}' nie istnieje.")
        return {
            "id": row["id"],
            "name": row["name"],
            "graph": json.loads(row["graph_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def create(self, req: PipelineSaveRequest) -> dict[str, Any]:
        pipeline_id = f"pipe_{uuid.uuid4().hex[:10]}"
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO pipelines (id, name, graph_json, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (pipeline_id, req.name.strip(), req.graph.model_dump_json(), now, now),
            )
        return self.get(pipeline_id)

    def update(self, pipeline_id: str, req: PipelineSaveRequest) -> dict[str, Any]:
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE pipelines SET name = ?, graph_json = ?, updated_at = ? WHERE id = ?",
                (req.name.strip(), req.graph.model_dump_json(), now, pipeline_id),
            )
        if cur.rowcount == 0:
            raise ResourceNotFoundError(f"Potok '{pipeline_id}' nie istnieje.")
        return self.get(pipeline_id)

    def delete(self, pipeline_id: str) -> None:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM pipelines WHERE id = ?", (pipeline_id,))
        if cur.rowcount == 0:
            raise ResourceNotFoundError(f"Potok '{pipeline_id}' nie istnieje.")

    def referenced_file_ids(self) -> set[str]:
        """Zbiory, na których opierają się zapisane potoki; nie wolno ich nadpisać."""
        with self._connect() as conn:
            rows = conn.execute("SELECT graph_json FROM pipelines").fetchall()
        found: set[Any] = set()
        for row in rows:
            for node in json.loads(row["graph_json"])["nodes"]:
                data = node.get("data") or {}
                request = data.get("request") or {}
                found.update([data.get("fileId"), request.get("file_id")])
                found.update(data.get("inputs") or [])
        return {file_id for file_id in found if isinstance(file_id, str)}
