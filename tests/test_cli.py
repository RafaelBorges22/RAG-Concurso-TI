import shutil

import pytest
from typer.testing import CliRunner

from rag_concursos import cli

runner = CliRunner()


@pytest.fixture
def ambiente(tmp_path, docs_dir, monkeypatch, fake_embedder):
    d = tmp_path / "docs"
    d.mkdir()
    shutil.copy(docs_dir / "DOC 01 - SQL e SGBDs.pdf", d)
    monkeypatch.setenv("DOCS_DIR", str(d))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)  # evita ler o .env real
    monkeypatch.setattr(cli, "make_embedder", lambda settings: fake_embedder)
    return tmp_path


def test_cli_ingest_e_buscar(ambiente):
    r = runner.invoke(cli.app, ["ingest"])
    assert r.exit_code == 0, r.output
    assert "Processados: 1" in r.output
    r = runner.invoke(cli.app, ["buscar", "COUNT em LEFT JOIN", "--doc", "1"])
    assert r.exit_code == 0, r.output
    assert "DOC 01, p." in r.output


def test_cli_buscar_sem_indice(ambiente):
    r = runner.invoke(cli.app, ["buscar", "x"])
    assert r.exit_code == 2
    assert "rag ingest" in r.output


def test_cli_perguntar_sem_llm(ambiente, monkeypatch):
    from rag_concursos.llm.client import LLMUnavailable

    assert runner.invoke(cli.app, ["ingest"]).exit_code == 0

    def sem_llm(settings):
        raise LLMUnavailable("Nenhum provedor de LLM configurado. Defina GEMINI_API_KEY...")

    monkeypatch.setattr(cli, "make_llm", sem_llm)
    r = runner.invoke(cli.app, ["perguntar", "x"])
    assert r.exit_code == 2
    assert "Nenhum provedor" in r.output


def test_cli_perguntar_mostra_fontes_e_aviso(ambiente, monkeypatch, fake_llm_cls):
    assert runner.invoke(cli.app, ["ingest"]).exit_code == 0
    monkeypatch.setattr(cli, "make_llm", lambda s: fake_llm_cls(["UNION ALL mantém duplicatas [1]."]))
    r = runner.invoke(cli.app, ["perguntar", "union all"])
    assert r.exit_code == 0, r.output
    assert "Fontes:" in r.output and "[1] DOC 01, p." in r.output
    monkeypatch.setattr(cli, "make_llm", lambda s: fake_llm_cls(["Sem fonte."]))
    r = runner.invoke(cli.app, ["perguntar", "outra pergunta"])
    assert "Atenção: a resposta não citou nenhum trecho" in r.output
