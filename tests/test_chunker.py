from rag_concursos.material.chunker import chunk_document
from rag_concursos.material.models import DocMeta, Line, Section

META = DocMeta(1, "SQL e SGBDs", "A", 21, "DOC 01.pdf")


def L(p, t):
    return Line(p, t)


def test_pegadinha_nao_e_cortada_e_questoes_ficam_fora():
    item = "6. **COUNT(*) em LEFT JOIN**. O grupo sem par aparece com 1 em vez de 0."
    secs = [Section(4, "Pegadinhas de banca", [L(14, item), L(14, "continua a pegadinha 6"), L(15, "7. Outra.")]),
            Section(5, "Questões inéditas", [L(16, "Questão 1 (estilo FGV)")])]
    chunks = chunk_document(META, secs, max_chars=60)
    assert chunks[0].texto == item + "\ncontinua a pegadinha 6"
    assert chunks[0].id == "01-s4-001" and chunks[1].pagina_inicial == 15
    assert all(c.secao != "Questões inéditas" for c in chunks)


def test_sobreposicao_na_teoria():
    linhas = [L(3, "a" * 50), L(3, "b" * 50), L(4, "c" * 50)]
    chunks = chunk_document(META, [Section(2, "Teoria essencial", linhas)], max_chars=110)
    assert chunks[1].texto.startswith("b" * 50)
    assert (chunks[1].pagina_inicial, chunks[1].pagina_final) == (3, 4)


def test_sem_sobreposicao_fora_da_teoria():
    linhas = [L(3, "a" * 50), L(3, "b" * 50), L(4, "c" * 50)]
    chunks = chunk_document(META, [Section(6, "Resumo de revisão", linhas)], max_chars=110)
    assert chunks[1].texto == "c" * 50


def test_metadados_propagados():
    c = chunk_document(META, [Section(7, "Checklist", [L(23, "x")])])[0]
    assert (c.doc_id, c.tema, c.prioridade, c.secao) == (1, "SQL e SGBDs", "A", "Checklist")


def test_secao_vazia_nao_gera_trecho():
    assert chunk_document(META, [Section(3, "Tabelas de comparação", [])]) == []
