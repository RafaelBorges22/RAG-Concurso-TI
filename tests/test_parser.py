from rag_concursos.material.models import SECOES
from rag_concursos.material.parser import parse_document, parse_header, split_sections


def test_header_prioridade_com_texto_extra():
    p1 = ("DOC 24. Legislação específica do órgão\n"
          "Concursos de TI: Desenvolvimento de Sistemas | Prioridade: A (depende do edital) | "
          "Questões no levantamento: não se aplica (depende do edital)\n")
    m = parse_header(p1, "DOC 24.pdf")
    assert (m.doc_id, m.tema, m.prioridade, m.questoes_levantamento) == (24, "Legislação específica do órgão", "A", None)


def test_header_com_contagem():
    p1 = "DOC 01. SQL e SGBDs\nConcursos de TI: X   |   Prioridade: A | Questões no levantamento: 21\n"
    m = parse_header(p1, "DOC 01.pdf")
    assert (m.doc_id, m.prioridade, m.questoes_levantamento, m.arquivo) == (1, "A", 21, "DOC 01.pdf")


def test_item_numerado_nao_vira_secao():
    pages = ["1. Mapa do tema\nintro\n2. Teoria essencial\n1. FROM e JOIN (monta o conjunto)\nx",
             "3. Tabelas de comparação\nt\n4. Pegadinhas de banca\np\n5. Questões inéditas\nq\n"
             "6. Resumo de revisão\nr\n7. Checklist\nc"]
    secs = split_sections(pages, "DOC 01. X")
    assert [s.nome for s in secs] == list(SECOES)
    assert "1. FROM e JOIN (monta o conjunto)" in [l.texto for l in secs[1].linhas]
    assert secs[2].linhas[0].pagina == 2


def test_texto_antes_da_secao_1_vira_introducao():
    secs = split_sections(["Este documento é um guia.\n1. Mapa do tema\nm"], "DOC 24. X")
    assert (secs[0].numero, secs[0].nome, secs[0].linhas[0].texto) == (0, "Introdução", "Este documento é um guia.")


def test_todos_os_docs_tem_7_secoes(docs_dir):
    for pdf in sorted(docs_dir.glob("DOC *.pdf")):
        meta, secs = parse_document(pdf)
        assert [s.nome for s in secs if s.numero > 0] == list(SECOES), pdf.name
    assert meta.doc_id == 25
