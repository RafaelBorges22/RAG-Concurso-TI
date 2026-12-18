"""Configuração lida do .env e de variáveis de ambiente."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator

from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    docs_dir: Path = Path("Documents")
    data_dir: Path = Path("data")
    provas_dir: Path = Path("ProvasEGabaritos")
    provas_config: Path = Path("provas.yaml")
    embedding_model: str = "intfloat/multilingual-e5-small"
    llm_providers: Annotated[list[str], NoDecode] = ["gemini", "groq"]
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    groq_api_key: str | None = None
    groq_model: str | None = None
    top_k: int = 5
    web_dir: Path = Path("web/dist")
    # Pasta do histórico de estudo; vazia = DATA_DIR. No Docker fica num volume, separada do índice da imagem.
    historico_dir: Path | None = None
    # Site aberto: cada visitante usa a própria chave (enviada pelo navegador) e tem o próprio histórico.
    modo_publico: bool = False
    limite_perguntas_por_minuto: int = 0  # por IP; 0 = sem limite

    @field_validator("llm_providers", mode="before")
    @classmethod
    def _aceita_csv(cls, v):
        """Aceita JSON (["gemini","groq"]) ou lista simples (gemini,groq)."""
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                import json

                return json.loads(v)
            return [p.strip() for p in v.split(",") if p.strip()]
        return v

    @property
    def db_path(self) -> Path:
        return self.data_dir / "rag.db"

    @property
    def desempenho_db(self) -> Path:
        return (self.historico_dir or self.data_dir) / "desempenho.db"

    def desempenho_db_do_visitante(self, usuario: str) -> Path:
        """Banco de histórico de um visitante do modo público (`usuario` já validado como UUID)."""
        return (self.historico_dir or self.data_dir) / "usuarios" / f"{usuario}.db"

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "index"


@lru_cache
def get_settings() -> Settings:
    return Settings()
