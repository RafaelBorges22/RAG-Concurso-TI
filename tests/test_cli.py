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
