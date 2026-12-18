from pathlib import Path

from rag_concursos.config import Settings


def test_defaults():
    s = Settings(_env_file=None)
    assert s.docs_dir == Path("Documents")
    assert s.db_path == Path("data") / "rag.db"
    assert s.index_dir == Path("data") / "index"
    assert s.llm_providers == ["gemini", "groq"]
    assert s.top_k == 5


def test_env_override(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "algum-modelo")
    monkeypatch.setenv("TOP_K", "8")
    s = Settings(_env_file=None)
    assert s.groq_model == "algum-modelo" and s.top_k == 8


def test_historico_dir_separa_o_desempenho(monkeypatch):
    assert Settings(_env_file=None).desempenho_db == Path("data") / "desempenho.db"
    monkeypatch.setenv("HISTORICO_DIR", "/historico")
    s = Settings(_env_file=None)
    assert s.desempenho_db == Path("/historico") / "desempenho.db"
    assert s.db_path == Path("data") / "rag.db"
