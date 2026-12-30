from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Konfiguracja aplikacji. Każdą wartość można nadpisać zmienną środowiskową
    o tej samej nazwie (np. STORAGE_DIR) albo wpisem w pliku .env.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Katalog na pliki Parquet z wgranymi zbiorami danych
    storage_dir: str = "storage/datasets"
    # Plik bazy SQLite: zapisane wykresy, układy dashboardów i profil marki
    sqlite_db_path: str = "storage/app.db"
    # Lista JSON, np. CORS_ORIGINS='["http://localhost:5173"]'
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # Liczba wierszy podglądu zwracana po zmianie kroków potoku
    preview_limit: int = 50
    # Konfiguracja Sandboxa Pythona
    sandbox_image: str = "python-sandbox:latest"
    sandbox_timeout_seconds: float = 8.0
    sandbox_memory_limit: str = "4g"
    sandbox_cpu_limit: str = "1.0"
    sandbox_pids_limit: int = 128
    sandbox_max_concurrent: int = 3
    # Strefa czasowa daty wygenerowania raportu (kontener domyślnie działa w UTC)
    report_timezone: str = "Europe/Warsaw"
    # Model językowy do opisów w raporcie: dowolny serwer z API zgodnym z OpenAI
    # (Ollama, vLLM, OpenAI, OpenRouter...). Domyślnie Ollama z docker compose --profile ai.
    llm_base_url: str = "http://ollama:11434/v1"
    llm_model: str = "gemma3:4b"
    # Ollama nie sprawdza klucza, ale biblioteka openai wymaga niepustej wartości
    llm_api_key: str = "ollama"
    llm_timeout_s: float = 60.0
    llm_temperature: float = 0.2


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
