import json
import os
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

from app.exceptions import ResourceNotFoundError
from app.schemas.dashboards import (
    DashboardCreateRequest,
    DashboardUpdateRequest,
    SavedChartCreateRequest,
    SavedChartUpdateRequest,
)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class DashboardStore:
    """
    Trwały magazyn SQLite dla zapisanych wykresów oraz układów dashboardów.
    Każda operacja otwiera własne lekkie połączenie (bezpieczne dla puli wątków FastAPI).
    """

    def __init__(self, db_path: str):
        self.db_path = db_path
        parent = os.path.dirname(os.path.abspath(self.db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS dashboards (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    file_id TEXT,
                    layout_json TEXT NOT NULL DEFAULT '[]',
                    tiles_json TEXT NOT NULL DEFAULT '[]',
                    filters_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS saved_charts (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    file_id TEXT,
                    spec_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    @staticmethod
    def _row_to_dashboard(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "file_id": row["file_id"],
            "layout": json.loads(row["layout_json"]),
            "tiles": json.loads(row["tiles_json"]),
            "global_filters": json.loads(row["filters_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _row_to_chart(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "file_id": row["file_id"],
            "spec": json.loads(row["spec_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    # --- DASHBOARDY ---

    def list_dashboards(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM dashboards ORDER BY updated_at DESC").fetchall()
        return [self._row_to_dashboard(r) for r in rows]

    def get_dashboard(self, dashboard_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM dashboards WHERE id = ?", (dashboard_id,)).fetchone()
        if row is None:
            raise ResourceNotFoundError(f"Dashboard '{dashboard_id}' nie istnieje.")
        return self._row_to_dashboard(row)

    def save_dashboard(self, req: DashboardCreateRequest) -> dict[str, Any]:
        dash_id = req.id or f"dash_{uuid.uuid4().hex[:10]}"
        now = _now_iso()
        layout_str = json.dumps([item.model_dump() for item in req.layout])
        tiles_str = json.dumps([tile.model_dump() for tile in req.tiles])
        filters_str = json.dumps(req.global_filters)

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT created_at FROM dashboards WHERE id = ?", (dash_id,)
            ).fetchone()
            created_at = existing["created_at"] if existing else now

            conn.execute(
                """
                INSERT INTO dashboards (
                    id, name, description, file_id,
                    layout_json, tiles_json, filters_json,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    description = excluded.description,
                    file_id = excluded.file_id,
                    layout_json = excluded.layout_json,
                    tiles_json = excluded.tiles_json,
                    filters_json = excluded.filters_json,
                    updated_at = excluded.updated_at
                """,
                (
                    dash_id,
                    req.name.strip(),
                    req.description,
                    req.file_id,
                    layout_str,
                    tiles_str,
                    filters_str,
                    created_at,
                    now,
                ),
            )
        return self.get_dashboard(dash_id)

    def update_dashboard(self, dashboard_id: str, req: DashboardUpdateRequest) -> dict[str, Any]:
        current = self.get_dashboard(dashboard_id)
        now = _now_iso()

        name = req.name.strip() if req.name is not None else current["name"]
        description = req.description if req.description is not None else current["description"]
        file_id = req.file_id if "file_id" in req.model_fields_set else current["file_id"]
        layout = (
            [item.model_dump() for item in req.layout]
            if req.layout is not None
            else current["layout"]
        )
        tiles = (
            [tile.model_dump() for tile in req.tiles] if req.tiles is not None else current["tiles"]
        )
        global_filters = (
            req.global_filters if req.global_filters is not None else current["global_filters"]
        )

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE dashboards
                SET name = ?, description = ?, file_id = ?,
                    layout_json = ?, tiles_json = ?, filters_json = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    name,
                    description,
                    file_id,
                    json.dumps(layout),
                    json.dumps(tiles),
                    json.dumps(global_filters),
                    now,
                    dashboard_id,
                ),
            )
        return self.get_dashboard(dashboard_id)

    def delete_dashboard(self, dashboard_id: str) -> None:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM dashboards WHERE id = ?", (dashboard_id,))
        if cur.rowcount == 0:
            raise ResourceNotFoundError(f"Dashboard '{dashboard_id}' nie istnieje.")

    # --- ZAPISANE WYKRESY ---

    def list_charts(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM saved_charts ORDER BY updated_at DESC").fetchall()
        return [self._row_to_chart(r) for r in rows]

    def get_chart(self, chart_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM saved_charts WHERE id = ?", (chart_id,)).fetchone()
        if row is None:
            raise ResourceNotFoundError(f"Wykres '{chart_id}' nie istnieje.")
        return self._row_to_chart(row)

    def save_chart(self, req: SavedChartCreateRequest) -> dict[str, Any]:
        chart_id = req.id or f"chart_{uuid.uuid4().hex[:10]}"
        now = _now_iso()
        spec_str = json.dumps(req.spec)

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT created_at FROM saved_charts WHERE id = ?", (chart_id,)
            ).fetchone()
            created_at = existing["created_at"] if existing else now

            conn.execute(
                """
                INSERT INTO saved_charts (id, name, file_id, spec_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    file_id = excluded.file_id,
                    spec_json = excluded.spec_json,
                    updated_at = excluded.updated_at
                """,
                (chart_id, req.name.strip(), req.file_id, spec_str, created_at, now),
            )
        return self.get_chart(chart_id)

    def update_chart(self, chart_id: str, req: SavedChartUpdateRequest) -> dict[str, Any]:
        current = self.get_chart(chart_id)
        now = _now_iso()

        name = req.name.strip() if req.name is not None else current["name"]
        file_id = req.file_id if "file_id" in req.model_fields_set else current["file_id"]
        spec = req.spec if req.spec is not None else current["spec"]

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE saved_charts
                SET name = ?, file_id = ?, spec_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (name, file_id, json.dumps(spec), now, chart_id),
            )
        return self.get_chart(chart_id)

    def delete_chart(self, chart_id: str) -> None:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM saved_charts WHERE id = ?", (chart_id,))
        if cur.rowcount == 0:
            raise ResourceNotFoundError(f"Wykres '{chart_id}' nie istnieje.")
