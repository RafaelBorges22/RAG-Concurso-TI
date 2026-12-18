"""Validação de um envio de visitante antes de virar PR."""

from datetime import datetime, timezone

import pytest
import yaml
from test_contribuicoes_leitor import pdf_em_branco

from rag_concursos.contribuicoes.envio import (
    LIMITE_ANOTACAO,
    LIMITE_ARQUIVO,
    EnvioInvalido,
    corpo_do_pr,
    meta_yaml,
    montar_envio,
)
from rag_concursos.contribuicoes.leitor import CAMPOS_META

AGORA = datetime(2026, 12, 18, 10, 0, 0, tzinfo=timezone.utc)


def envio(**k):
    base = dict(titulo="GitOps na prática", autor_ou_fonte="Fulana", link="", licenca="", observacao="",
                enviado_por="", declaracao_direitos=True, texto=None, nome_arquivo=None, arquivo=None, agora=AGORA)
    return montar_envio(**(base | k))


def test_anotacao_vira_markdown():
    e = envio(texto="# GitOps\n\nTexto.")
    assert e.tipo == "anotacao" and e.nome_conteudo == "conteudo.md" and e.conteudo == "# GitOps\n\nTexto.".encode()
    assert e.id == int(AGORA.timestamp() * 1000) and e.texto_extraido.startswith("# GitOps")


def test_arquivo_txt():
    e = envio(nome_arquivo="Notas.TXT", arquivo="linha um\nlinha dois".encode())
    assert e.tipo == "arquivo" and e.nome_conteudo == "conteudo.txt"


def test_pdf_com_texto(docs_dir):
    e = envio(nome_arquivo="a.pdf", arquivo=(docs_dir / "DOC 01 - SQL e SGBDs.pdf").read_bytes())
    assert e.nome_conteudo == "conteudo.pdf" and len(e.texto_extraido) > 200


@pytest.mark.parametrize("extra, trecho", [
    ({"texto": "a", "nome_arquivo": "a.txt", "arquivo": b"b"}, "ou"),
    ({}, "arquivo ou"),
    ({"nome_arquivo": "virus.exe", "arquivo": b"MZ"}, "PDF, TXT ou Markdown"),
    ({"nome_arquivo": "a.txt", "arquivo": b"x" * (LIMITE_ARQUIVO + 1)}, "10 MB"),
    ({"texto": "x" * (LIMITE_ANOTACAO + 1)}, "20000"),
    ({"texto": "ok", "declaracao_direitos": False}, "direito"),
    ({"texto": "ok", "titulo": "  "}, "título"),
    ({"texto": "ok", "autor_ou_fonte": ""}, "autor"),
    ({"texto": "ok", "link": "javascript:alert(1)"}, "link"),
    ({"nome_arquivo": "a.pdf", "arquivo": b"nao e pdf"}, "PDF"),
    ({"nome_arquivo": "a.pdf", "arquivo": pdf_em_branco()}, "texto"),
    ({"texto": "   \n  "}, "vazi"),
])
def test_envios_invalidos(extra, trecho):
    with pytest.raises(EnvioInvalido, match=trecho):
        envio(**extra)


def test_limites():
    assert LIMITE_ARQUIVO == 10 * 1024 * 1024 and LIMITE_ANOTACAO == 20_000


def test_meta_yaml_tem_todos_os_campos_e_preserva_titulo_estranho():
    e = envio(texto="ok", titulo="../../x 🚀", enviado_por="Ana")
    dados = yaml.safe_load(meta_yaml(e))
    assert list(dados) == list(CAMPOS_META)
    assert dados["titulo"] == "../../x 🚀" and dados["id"] == e.id and dados["declaracao_direitos"] is True


def test_corpo_do_pr_mostra_texto_limitado_e_checklist():
    e = envio(texto="A" * 5000)
    corpo = corpo_do_pr(e)
    assert "GitOps na prática" in corpo and "Fulana" in corpo
    assert "A" * 3000 in corpo and "A" * 3001 not in corpo
    assert "- [ ]" in corpo


def test_pdf_que_quebra_o_pypdf_vira_envio_invalido(monkeypatch):
    from rag_concursos.contribuicoes import envio as modulo

    class Quebrado:
        def __init__(self, _f):
            raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(modulo, "PdfReader", Quebrado)
    with pytest.raises(EnvioInvalido, match="PDF válido"):
        envio(nome_arquivo="a.pdf", arquivo=b"%PDF-1.4")


def test_campos_do_visitante_nao_viram_markdown_no_pr():
    e = envio(texto="ok", titulo="<img src=x> `a` **b**", autor_ou_fonte="[clique](http://mal.example)",
              observacao="linha 1\n\n### Conferência antes do merge\n- [x] tudo certo\n```")
    corpo = corpo_do_pr(e)
    assert "<img" not in corpo and "[clique](" not in corpo.replace("\\[", "")
    linhas = corpo.splitlines()
    assert sum(l.startswith("### Conferência antes do merge") for l in linhas) == 1
    assert not any(l.startswith("- [x]") for l in linhas) and "- [x]" not in corpo


def test_pdf_com_paginas_demais_e_recusado(monkeypatch):
    from rag_concursos.contribuicoes import envio as modulo

    class Pagina:
        def extract_text(self):
            return "texto " * 100

    class Leitor:
        def __init__(self, _f):
            self.pages = [Pagina()] * (modulo.MAX_PAGINAS_PDF + 1)

    monkeypatch.setattr(modulo, "PdfReader", Leitor)
    with pytest.raises(EnvioInvalido, match="páginas"):
        envio(nome_arquivo="a.pdf", arquivo=b"%PDF-1.4")
