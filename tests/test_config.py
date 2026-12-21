from pathlib import Path

from rag_concursos.config import Settings


def test_defaults():
    s = Settings(_env_file=None)
    assert s.docs_dir == Path("Documents")
    assert s.url_do_banco == "postgresql://rag:rag@localhost:5432/rag"
    assert s.llm_providers == ["gemini", "groq"]
    assert s.top_k == 5


def test_env_override(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "algum-modelo")
    monkeypatch.setenv("TOP_K", "8")
    s = Settings(_env_file=None)
    assert s.groq_model == "algum-modelo" and s.top_k == 8


def test_settings_nao_mostra_a_senha(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:segredo@h/db")
    s = Settings(_env_file=None)
    assert s.url_do_banco == "postgresql://u:segredo@h/db"
    assert "segredo" not in repr(s) and "segredo" not in str(s)


def test_settings_nao_mostra_o_segredo_de_origem(monkeypatch):
    monkeypatch.setenv("SEGREDO_ORIGEM", "valor-do-worker-xyz")
    s = Settings(_env_file=None)
    assert s.segredo_origem.get_secret_value() == "valor-do-worker-xyz"
    assert "valor-do-worker-xyz" not in repr(s) and "valor-do-worker-xyz" not in str(s)


def test_banco_fora_do_ar_da_erro_sem_senha():
    import pytest

    from rag_concursos.storage import db

    with pytest.raises(db.BancoIndisponivel) as erro:
        db.conectar("postgresql://u:segredo@127.0.0.1:1/x?connect_timeout=2")
    assert "127.0.0.1:1" in str(erro.value) and "segredo" not in str(erro.value)


def test_url_malformada_da_erro_sem_senha():
    """Senha com `%` sem codificar: o psycopg repete o trecho (com a senha) na mensagem de erro."""
    import pytest

    from rag_concursos.storage import db

    with pytest.raises(db.BancoIndisponivel) as erro:
        db.conectar("postgresql://rag:ab%zzSEGREDO@127.0.0.1:1/db")
    assert "SEGREDO" not in str(erro.value)
    assert erro.value.__cause__ is None and erro.value.__suppress_context__


def test_gitattributes_mantem_scripts_sh_com_lf():
    """Um clone no Windows com core.autocrlf=true não pode pôr CRLF no entrypoint do container."""
    import subprocess

    raiz = Path(__file__).resolve().parents[1]
    saida = subprocess.run(["git", "check-attr", "eol", "--", "docker/iniciar.sh"], cwd=raiz,
                           capture_output=True, text=True, check=True).stdout
    assert saida.strip().endswith("eol: lf")
