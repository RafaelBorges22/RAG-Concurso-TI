"""Testes do parser genérico de gabaritos."""

import pytest

from rag_concursos.provas.gabarito import parse_gabarito

GRADE = "Cargo X Tipo 1\n1 2 3 4 5\nC E D A E\nOutro cargo\n1 2 3 4 5\nA A A A A"


def test_grade():
    esperado = {1: "C", 2: "E", 3: "D", 4: "A", 5: "E"}
    assert parse_gabarito(GRADE, "cargo x tipo 1", 5) == esperado


def test_grade_com_numero_repetido():
    texto = "B\n1 2 3\nA B C\n4 4 6\nD E A"  # erro de digitação estilo IBGE
    esperado = {1: "A", 2: "B", 3: "C", 4: "D", 5: "E", 6: "A"}
    assert parse_gabarito(texto, "B", 6) == esperado


def test_pares_com_hifen():
    texto = "BL\n01 - A 02 - C 03 - *"
    assert parse_gabarito(texto, "BL", 3) == {1: "A", 2: "C", 3: None}


def test_colunas_intercaladas_e_asterisco_de_alteracao():
    texto = "CARGO: Y\nQUESTÃO GABARITO QUESTÃO GABARITO\n1 C 3 anulada\n2 A* 4 B"
    esperado = {1: "C", 2: "A", 3: None, 4: "B"}
    assert parse_gabarito(texto, "CARGO: Y", 4) == esperado


def test_pares_colados_com_hifen():
    assert parse_gabarito("BL\n1-C 2-A", "BL", 2) == {1: "C", 2: "A"}


def test_pares_colados_com_ponto_e_parenteses():
    assert parse_gabarito("BL\n1.A 2.B", "BL", 2) == {1: "A", 2: "B"}
    assert parse_gabarito("BL\n1) C 2) D", "BL", 2) == {1: "C", 2: "D"}


def test_palavra_acentuada_colada_em_numero_nao_gera_resposta():
    texto = "BL\n1 QUESTÃO2 Análise3 C 2 D"
    assert parse_gabarito(texto, "BL", 2) == {1: "C", 2: "D"}


def test_x_anulada():
    assert parse_gabarito("G\n1 2\nX A", "G", 2) == {1: None, 2: "A"}


def test_bloco_com_espacos_diferentes():
    assert parse_gabarito("TIPO  1\n1\nB", "TIPO 1", 1) == {1: "B"}


def test_bloco_ausente():
    with pytest.raises(ValueError, match="Z"):
        parse_gabarito("nada", "Z", 1)


def test_respostas_insuficientes():
    with pytest.raises(ValueError, match="2 de 3"):
        parse_gabarito("Z\n1 2\nA B", "Z", 3)
