"""Configuração lida do .env e de variáveis de ambiente."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    docs_dir: Path = Path("Documents")
    data_dir: Path = Path("data")
    embedding_model: str = "intfloat/multilingual-e5-small"
    llm_providers: list[str] = ["gemini", "groq"]
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    groq_api_key: str | None = None
    groq_model: str | None = None
    top_k: int = 5

    @property
    def db_path(self) -> Path:
        return self.data_dir / "rag.db"

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "index"


@lru_cache
def get_settings() -> Settings:
    return Settings()
