import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import UTC, datetime


@dataclass(frozen=True)
class Brand:
    """Marka klienta. Pusty tekst oznacza wartość domyślną aplikacji lub raportu."""

    name: str = ""
    # Wygląd aplikacji
    primary_color: str = ""
    font: str = ""
    # Wygląd raportu PDF, niezależny od aplikacji
    report_primary_color: str = ""
    report_font: str = ""
    logo: bytes | None = None
    logo_type: str | None = None
    updated_at: str = ""


class BrandStore:
    """
    Profil marki w bazie SQLite, wspólnej z dashboardami. Jest jeden na całą instalację,
    bo aplikacja nie ma kont użytkowników, dlatego tabela ma najwyżej jeden wiersz.
    """

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS brand (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    name TEXT NOT NULL,
                    primary_color TEXT NOT NULL,
                    font TEXT NOT NULL,
                    logo BLOB,
                    logo_type TEXT,
                    updated_at TEXT NOT NULL,
                    report_primary_color TEXT NOT NULL DEFAULT '',
                    report_font TEXT NOT NULL DEFAULT ''
                )
                """
            )
            self._split_appearance(conn)

    @staticmethod
    def _split_appearance(conn: sqlite3.Connection) -> None:
        """
        W starszych bazach kolor i czcionka były wspólne dla aplikacji i raportu.
        Zapisane wartości trafiają w oba miejsca, więc po aktualizacji nic nie zmienia wyglądu.
        """
        # Blokada przed sprawdzeniem: tylko jedno połączenie doda kolumny i przepisze wartości
        conn.execute("BEGIN IMMEDIATE")
        if "report_font" in {row["name"] for row in conn.execute("PRAGMA table_info(brand)")}:
            return
        for column in ("report_primary_color", "report_font"):
            conn.execute(f"ALTER TABLE brand ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
        conn.execute("UPDATE brand SET report_primary_color = primary_color, report_font = font")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _read(conn: sqlite3.Connection) -> Brand:
        row = conn.execute(
            "SELECT name, primary_color, font, report_primary_color, report_font, "
            "logo, logo_type, updated_at FROM brand"
        ).fetchone()
        return Brand(**row) if row else Brand()

    def get(self) -> Brand:
        with closing(self._connect()) as conn:
            return self._read(conn)

    def update(self, **changes) -> Brand:
        """Zmienia podane pola profilu, pozostałe zostawia bez zmian."""
        with closing(self._connect()) as conn, conn:
            # Blokada przed odczytem: równoległa zmiana innego pola nie zostanie nadpisana
            conn.execute("BEGIN IMMEDIATE")
            brand = replace(self._read(conn), **changes, updated_at=datetime.now(UTC).isoformat())
            conn.execute(
                "REPLACE INTO brand (id, name, primary_color, font, report_primary_color, "
                "report_font, logo, logo_type, updated_at) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    brand.name,
                    brand.primary_color,
                    brand.font,
                    brand.report_primary_color,
                    brand.report_font,
                    brand.logo,
                    brand.logo_type,
                    brand.updated_at,
                ),
            )
        return brand

    def reset(self) -> Brand:
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM brand")
        return Brand()
