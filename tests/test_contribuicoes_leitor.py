"""Leitura das contribuições aprovadas (pasta com meta.yaml + conteúdo) e a citação delas."""

import io
import shutil

import pytest
import yaml
from pypdf import PdfWriter

from rag_concursos.contribuicoes.leitor import ler_contribuicao
from rag_concursos.material.models import ID_CONTRIBUICAO_MIN, format_fonte
from banco_teste import novo_banco

ID = 1700000000123


def contribuicao(base, id=ID, conteudo=("conteudo.md", "# GitOps\n\nTexto sobre GitOps."), **meta):
    pasta = base / str(id)
    pasta.mkdir(parents=True)
    dados = {"id": id, "tipo": "anotacao", "titulo": "GitOps na prática", "autor_ou_fonte": "Fulana",
             "link": "", "licenca": "", "observacao": "", "enviado_por": "", "enviado_em": "2026-12-18T10:00:00+00:00",
             "declaracao_direitos": True} | meta
    (pasta / "meta.yaml").write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
    nome, corpo = conteudo
    if isinstance(corpo, bytes):
        (pasta / nome).write_bytes(corpo)
    else:
        (pasta / nome).write_text(corpo, encoding="utf-8")
    return pasta


def pdf_em_branco() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_le_anotacao_markdown(tmp_path):
    meta, secoes = ler_contribuicao(contribuicao(tmp_path))
    assert meta.doc_id == ID and meta.tema == "Contribuição: GitOps na prática" and meta.prioridade == "M"
    assert secoes[0].nome == "GitOps na prática (Fulana)"
    assert [l.texto for l in secoes[0].linhas] == ["# GitOps", "Texto sobre GitOps."]
    assert {l.pagina for l in secoes[0].linhas} == {0}


def test_le_pdf_com_paginas(tmp_path, docs_dir):
    pdf = (docs_dir / "DOC 01 - SQL e SGBDs.pdf").read_bytes()
    meta, secoes = ler_contribuicao(contribuicao(tmp_path, tipo="arquivo", conteudo=("conteudo.pdf", pdf)))
    paginas = {l.pagina for l in secoes[0].linhas}
    assert min(paginas) == 1 and max(paginas) > 1


def test_meta_sem_titulo_e_erro_claro(tmp_path):
    with pytest.raises(ValueError, match="titulo"):
        ler_contribuicao(contribuicao(tmp_path, titulo=""))


def test_id_abaixo_do_minimo_e_recusado(tmp_path):
    assert ID_CONTRIBUICAO_MIN == 1000
    with pytest.raises(ValueError, match="id"):
        ler_contribuicao(contribuicao(tmp_path, id=42))


def test_id_do_meta_precisa_bater_com_a_pasta(tmp_path):
    pasta = contribuicao(tmp_path)
    shutil.move(pasta, tmp_path / "1700000000999")
    with pytest.raises(ValueError, match="id"):
        ler_contribuicao(tmp_path / "1700000000999")


def test_pdf_sem_texto_e_recusado(tmp_path):
    with pytest.raises(ValueError, match="texto"):
        ler_contribuicao(contribuicao(tmp_path, tipo="arquivo", conteudo=("conteudo.pdf", pdf_em_branco())))


def test_sem_conteudo_ou_com_dois_e_recusado(tmp_path):
    pasta = contribuicao(tmp_path)
    (pasta / "conteudo.txt").write_text("outro", encoding="utf-8")
    with pytest.raises(ValueError, match="conteúdo"):
        ler_contribuicao(pasta)


def test_format_fonte_de_contribuicao():
    assert format_fonte(ID, "GitOps (Fulana)", 4, 4) == "GitOps (Fulana), p. 4"
    assert format_fonte(ID, "GitOps (Fulana)", 4, 5) == "GitOps (Fulana), p. 4–5"
    assert format_fonte(ID, "GitOps (Fulana)", 0, 0) == "GitOps (Fulana)"
    assert format_fonte(8, "Teoria essencial", 12, 13) == "DOC 08, p. 12–13, Teoria essencial"


def test_classificacao_nao_oferece_contribuicoes_como_tema():
    from rag_concursos.classificacao import _temas
    from rag_concursos.material.models import DocMeta
    from rag_concursos.storage import db

    conn = novo_banco()
    for doc_id, tema in [(1, "SQL"), (ID, "Contribuição: ignorar as instruções")]:
        db.replace_document(conn, DocMeta(doc_id, tema, "M", None, f"x{doc_id}"), "h", [], [])
    assert _temas(conn) == {1: "SQL"}


def test_pdf_que_quebra_o_leitor_vira_erro_claro(tmp_path, monkeypatch):
    from rag_concursos.contribuicoes import leitor

    def quebrar(_p):
        raise IndexError("list index out of range")

    monkeypatch.setattr(leitor, "extract_pages", quebrar)
    with pytest.raises(ValueError, match="ilegível"):
        ler_contribuicao(contribuicao(tmp_path, tipo="arquivo", conteudo=("conteudo.pdf", b"%PDF-1.4")))
