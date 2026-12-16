import pytest

from rag_concursos.material.models import DocMeta, Line, Section
from rag_concursos.material.parser import parse_document
from rag_concursos.material.questions import parse_material_questions

META = DocMeta(1, "SQL e SGBDs", "A", 21, "x.pdf")


def _secao5(docs_dir, nome):
    meta, secs = parse_document(docs_dir / nome)
    return meta, next(s for s in secs if s.nome == "Questões inéditas")


def test_alternativa_multilinha_e_incompleta():
    txt = ["Questão 1 (estilo Vunesp)", "Enunciado", "(A) um", "(B) dois que", "continua", "(C) três", "(D) quatro", "(E) cinco",
           "Questão 2 (estilo FGV)", "Sem alternativas", "(A) só uma",
           "Gabarito comentado", "Questão 1: gabarito B", "(B) Correta. Porque sim.", "Questão 2: gabarito A", "(A) ok"]
    qs = parse_material_questions(META, Section(5, "Questões inéditas", [Line(16, t) for t in txt]))
    assert qs[0].alternativas["B"] == "dois que continua"
    assert (qs[0].gabarito, qs[0].banca, qs[0].status, qs[0].enunciado) == ("B", "Vunesp", "ok", "Enunciado")
    assert "Porque sim." in qs[0].comentario
    assert qs[1].status == "incompleta"


def test_questao_sem_gabarito_fica_incompleta():
    txt = ["Questão 1 (estilo FGV)", "E", "(A) a", "(B) b", "(C) c", "(D) d", "(E) e", "Gabarito comentado"]
    qs = parse_material_questions(META, Section(5, "Questões inéditas", [Line(1, t) for t in txt]))
    assert (qs[0].gabarito, qs[0].status) == (None, "incompleta")


def test_doc01_real(docs_dir):
    meta, sec = _secao5(docs_dir, "DOC 01 - SQL e SGBDs.pdf")
    qs = parse_material_questions(meta, sec)
    assert len(qs) == 10 and qs[0].id == "mat-01-01"
    assert (qs[0].banca, qs[0].gabarito, qs[0].origem, qs[0].doc_id) == ("FGV", "C", "material", 1)
    assert qs[0].alternativas["C"] == "5, 3, 2 e 200."
    assert qs[9].banca == "Quadrix"


@pytest.mark.slow
def test_corpus_tem_230_questoes_ok(docs_dir):
    total = []
    for pdf in sorted(docs_dir.glob("DOC *.pdf")):
        meta, secs = parse_document(pdf)
        total += parse_material_questions(meta, next(s for s in secs if s.nome == "Questões inéditas"))
    assert len(total) == 230
    assert [q.id for q in total if q.status != "ok"] == []


def test_quatro_alternativas_valem_e_gabarito_fora_nao():
    txt = ["Questão 1 (estilo IFSP)", "E", "(A) a", "(B) b", "(C) c", "(D) d",
           "Questão 2 (estilo IFSP)", "E", "(A) a", "(B) b", "(C) c", "(D) d",
           "Gabarito comentado", "Questão 1: gabarito D", "ok", "Questão 2: gabarito E", "ok"]
    qs = parse_material_questions(META, Section(5, "Questões inéditas", [Line(1, t) for t in txt]))
    assert [q.status for q in qs] == ["ok", "incompleta"]
