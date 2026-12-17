"""Testes do extrator de questões (texto sintético, um cfg por estilo de banca)."""

from dataclasses import replace

import pytest

from rag_concursos.provas.config import ProvaConfig
from rag_concursos.provas.extrator import extrair_questoes, limpar_linhas

FGV = ProvaConfig(
    id="fgv-teste", orgao="O", banca="FGV", ano="2025", arquivo_prova="p.pdf",
    arquivo_gabarito="g.pdf", gabarito_status="preliminar", bloco="B", questoes=5,
    alternativas=5, marcador=r"^(\d{1,2})\s*$", sequencial=True,
    alternativa=r"^\(([A-E])\)\s*(.*)$",
)
IFSP = replace(FGV, id="ifsp-teste", marcador=r"^(\d{1,2})\s+(?=\S)", alternativas=4,
               alternativa=r"^\(\s*([A-D])\s*\)\s*(.*)$")
BRDE = replace(FGV, id="brde-teste", marcador=r"^QUESTÃO\s+(\d{2})\s+[–-]", sequencial=False,
               alternativa=r"^([A-E])\)\s*(.*)$")
UNICENTRO = replace(FGV, id="unicentro-teste", marcador=r"^(\d{1,2})\)\s+(?=\S)", questoes=1,
                    alternativas=4, alternativa=r"^([a-d])\)\s*(.*)$")


def _fgv(numero: int, pergunta: str, letras: str = "ABCDE") -> str:
    alternativas = "\n".join(f"({l}) opção {l.lower()} da questão {numero}" for l in letras)
    return f"{numero}\n{pergunta}\n{alternativas}"


def test_fgv_numero_sozinho_e_texto_base_da_q1():
    pagina = (
        "Texto – X\nO autor discute a eficácia das normas em vigor e o modo como elas\n"
        "mudam a vida das pessoas comuns.\n"
        + _fgv(1, "O título do texto indica que o autor pretende:") + "\n"
        + _fgv(2, "Assinale a opção que indica um sinônimo de célere.")
    )
    questoes = extrair_questoes([pagina], replace(FGV, questoes=2))
    assert sorted(questoes) == [1, 2]
    assert "Texto – X" in questoes[1].texto_base
    assert questoes[1].enunciado == "O título do texto indica que o autor pretende:"
    assert questoes[2].texto_base is None


def test_intervalo_de_texto_base():
    pagina = "\n".join([
        _fgv(1, "Assinale a opção que indica um sinônimo de célere."),
        "Leia o texto a seguir para responder às questões de 02 a 04:",
        "A cidade amanheceu coberta de neblina.",
        _fgv(2, "Segundo o texto, a cidade amanheceu como?"),
        _fgv(3, "No texto, a palavra neblina significa o quê?"),
        _fgv(4, "O tempo verbal do texto é predominantemente qual?"),
        _fgv(5, "Assinale a opção que indica um antônimo de célere."),
    ])
    questoes = extrair_questoes([pagina], FGV)
    for n in (2, 3, 4):
        assert "A cidade amanheceu coberta de neblina." in questoes[n].texto_base
        assert "texto-base" not in questoes[n].motivos_incompleta
    assert questoes[1].texto_base is None
    assert questoes[5].texto_base is None
    assert "neblina" not in questoes[1].alternativas["E"]


def test_alternativa_em_varias_linhas():
    pagina = (
        "1\nAssinale a opção correta sobre bancos de dados.\n"
        "(A) a\n(B) linha 1\ncontinua\n(C) c\n(D) d\n(E) e"
    )
    questoes = extrair_questoes([pagina], replace(FGV, questoes=1))
    assert questoes[1].alternativas["B"] == "linha 1 continua"


def test_rodape_e_cabecalho_repetido_removidos():
    paginas = [
        "Prova X – Página 1\n1\nAssinale a opção correta sobre redes.\n(A) a\n(B) b\n(C) c\n"
        "www.pciconcursos.com.br",
        "Prova X – Página 2\n(D) d\n(E) e\n2\nAssinale a opção correta sobre testes.\n(A) a\n"
        "www.pciconcursos.com.br",
        "Prova X – Página 3\n(B) b\n(C) c\n(D) d\n(E) e\nwww.pciconcursos.com.br",
    ]
    questoes = extrair_questoes(paginas, replace(FGV, questoes=2))
    assert sorted(questoes) == [1, 2]
    for q in questoes.values():
        for texto in q.alternativas.values():
            assert "Página" not in texto
            assert "pciconcursos" not in texto
        assert q.motivos_incompleta == []
    assert not any("Página" in linha for linha in limpar_linhas(paginas))


def test_marca_dagua_removida():
    pagina = "1\nAssinale a opção correta sobre redes.\n(A) a\npcimarkpci abc==\n(B) b\n(C) c\n(D) d\n(E) e"
    questoes = extrair_questoes([pagina], replace(FGV, questoes=1))
    q = questoes[1]
    assert "pcimarkpci" not in q.enunciado
    assert all("pcimarkpci" not in t for t in q.alternativas.values())
    assert q.alternativas["A"] == "a"


def test_sequencial_ignora_numero_fora_de_ordem():
    pagina = "\n".join([
        "1 Primeira questão sobre redes de computadores.",
        "(A) a", "(B) b", "(C) c", "(D) d",
        "2 Segunda questão sobre bancos de dados.",
        "(A) a", "(B) b", "(C) c", "(D) d",
        "3 Considere a notícia publicada em",
        "19 out. 2025 sobre segurança da informação.",
        "(A) a", "(B) b", "(C) c", "(D) d",
    ])
    questoes = extrair_questoes([pagina], replace(IFSP, questoes=3))
    assert sorted(questoes) == [1, 2, 3]
    assert "19 out. 2025" in questoes[3].enunciado


def test_nao_sequencial_aceita_fora_de_ordem():
    blocos = []
    for n in (1, 2, 4, 5, 3):
        blocos.append(f"QUESTÃO {n:02d} – Assinale a alternativa correta sobre o tema {n}.")
        blocos.extend(f"{l}) opção {l}" for l in "ABCDE")
    questoes = extrair_questoes(["\n".join(blocos)], BRDE)
    assert sorted(questoes) == [1, 2, 3, 4, 5]
    assert "tema 3" in questoes[3].enunciado


def test_minusculas_viram_maiusculas():
    pagina = "1) Assinale a alternativa correta sobre redes.\na) x\nb) y\nc) z\nd) w"
    questoes = extrair_questoes([pagina], UNICENTRO)
    assert questoes[1].alternativas == {"A": "x", "B": "y", "C": "z", "D": "w"}


def test_incompleta_figura():
    pagina = _fgv(1, "A figura abaixo representa um diagrama de classes. Assinale a opção correta.")
    questoes = extrair_questoes([pagina], replace(FGV, questoes=1))
    assert "figura" in questoes[1].motivos_incompleta


def test_incompleta_texto_sem_base():
    pagina = _fgv(1, "De acordo com o texto, assinale a opção correta.")
    questoes = extrair_questoes([pagina], replace(FGV, questoes=1))
    assert questoes[1].texto_base is None
    assert "texto-base" in questoes[1].motivos_incompleta


def test_incompleta_alternativa_faltando():
    pagina = _fgv(1, "Assinale a opção correta sobre redes.", letras="ABCD")
    questoes = extrair_questoes([pagina], replace(FGV, questoes=1))
    assert "alternativas" in questoes[1].motivos_incompleta


def test_questao_completa_sem_motivos():
    pagina = _fgv(1, "Assinale a opção correta sobre normalização de bancos de dados.")
    q = extrair_questoes([pagina], replace(FGV, questoes=1))[1]
    assert q.numero == 1
    assert q.enunciado == "Assinale a opção correta sobre normalização de bancos de dados."
    assert q.alternativas == {l: f"opção {l.lower()} da questão 1" for l in "ABCDE"}
    assert q.texto_base is None
    assert q.motivos_incompleta == []


# --- Ajustes feitos contra o formato real das provas (ver Rulings do relatório da Task 3) ---

_TEXTO_LONGO = (
    "A cidade amanheceu coberta de neblina e os moradores seguiram para o trabalho\n"
    "sem enxergar o fim da rua, como acontecia todos os anos naquela estação.\n"
)


def test_para_responder_abre_texto_base_do_intervalo():
    pagina = (
        _fgv(1, "Assinale a opção que indica um sinônimo de célere.") + "\n"
        "Para responder às questões 2 e 3, considere o trecho abaixo transcrito:\n"
        + _TEXTO_LONGO
        + _fgv(2, "No trecho, a palavra neblina significa o quê?") + "\n"
        + _fgv(3, "O tempo verbal do trecho é predominantemente qual?")
    )
    questoes = extrair_questoes([pagina], replace(FGV, questoes=3))
    assert "neblina" not in questoes[1].alternativas["E"]
    assert "Para responder" in questoes[2].texto_base
    assert questoes[3].texto_base == questoes[2].texto_base


def test_intervalo_em_ingles():
    pagina = (
        _fgv(1, "Assinale a opção que indica um sinônimo de célere.") + "\n"
        "READ TEXT I AND ANSWER QUESTIONS 2 TO 3\nTEXT I\n"
        "Computers are getting better at understanding what people say, but meaning\n"
        "still depends on context that machines rarely see.\n"
        + _fgv(2, "According to the text, computers are:") + "\n"
        + _fgv(3, "The word 'rarely' in the text means:")
    )
    questoes = extrair_questoes([pagina], replace(FGV, questoes=3))
    assert "Computers" not in questoes[1].alternativas["E"]
    assert "Computers are getting better" in questoes[2].texto_base
    assert questoes[3].motivos_incompleta == []


def test_titulo_de_secao_nao_vira_texto_base_nem_alternativa():
    pagina = "\n".join([
        _fgv(1, "Assinale a opção que indica um sinônimo de célere."),
        "LegisLação",
        _fgv(2, "De acordo com o texto da lei, assinale a opção correta."),
    ])
    questoes = extrair_questoes([pagina], replace(FGV, questoes=2))
    assert questoes[1].alternativas["E"] == "opção e da questão 1"
    assert questoes[2].texto_base is None
    assert "texto-base" in questoes[2].motivos_incompleta


def test_intervalo_lido_fora_de_ordem_nao_anexa_texto():
    blocos = [f"QUESTÃO 02 – De acordo com o texto, assinale a alternativa correta."]
    blocos += [f"{l}) opção {l}" for l in "ABCDE"]
    blocos += ["Leia o texto a seguir para responder às questões de 02 a 03:", _TEXTO_LONGO]
    blocos += [f"QUESTÃO 03 – Segundo o texto, assinale a alternativa correta."]
    blocos += [f"{l}) opção {l}" for l in "ABCDE"]
    questoes = extrair_questoes(["\n".join(blocos)], replace(BRDE, questoes=3))
    assert questoes[2].texto_base is None and questoes[3].texto_base is None
    assert "texto-base" in questoes[3].motivos_incompleta


def test_nao_sequencial_ignora_salto_grande():
    linhas = ["1 Primeira questão sobre redes de computadores, citada em", "19 out. 2025."]
    linhas += [f"( {l} ) opção {l}" for l in "ABCD"]
    questoes = extrair_questoes(["\n".join(linhas)], replace(IFSP, questoes=20, sequencial=False))
    assert sorted(questoes) == [1]
    assert "19 out. 2025." in questoes[1].enunciado


def test_folha_de_rascunho_removida():
    cfg = replace(FGV, questoes=2, marcador=r"^(\d{2})\.\s+")
    pagina = "\n".join([
        "01. Assinale a opção correta sobre redes.",
        "(A) a", "(B) b", "(C) c", "(D) d", "(E) e", "RASCUNHO",
        "rascunho02. Assinale a opção correta sobre testes.",
        "(A) a", "(B) b", "(C) c", "(D) d", "(E) e",
    ])
    questoes = extrair_questoes([pagina], cfg)
    assert sorted(questoes) == [1, 2]
    assert questoes[1].alternativas["E"] == "e"


def test_cabecalho_so_e_procurado_nas_bordas_da_pagina():
    paginas = [
        f"Prova X – Página {i}\nlinha de topo {i}\noutra linha {i}\nmais uma {i}\n"
        f"Quais estão corretas?\nfim da página {i}\nrodapé {i}"
        for i in (1, 2, 3)
    ]
    linhas = limpar_linhas(paginas)
    assert linhas.count("Quais estão corretas?") == 3
    assert not any(l.startswith("Prova X") for l in linhas)


def test_prova_discursiva_encerra_a_ultima_alternativa():
    pagina = (
        _fgv(1, "Assinale a opção correta sobre redes.") + "\n"
        "PROVA DISCURSIVA\nElabore um texto dissertativo sobre segurança."
    )
    q = extrair_questoes([pagina], replace(FGV, questoes=1))[1]
    assert q.alternativas["E"] == "opção e da questão 1"


def test_incompleta_letra_repetida():
    pagina = _fgv(1, "Assinale a opção correta sobre redes.") + "\n(A) alternativa de outra questão"
    q = extrair_questoes([pagina], replace(FGV, questoes=1))[1]
    assert "alternativas" in q.motivos_incompleta


def test_incompleta_alternativa_desproporcional():
    estranho = " ".join(["texto de outra coluna colado na alternativa"] * 6)
    pagina = _fgv(1, "Assinale a opção correta sobre redes.") + "\n" + estranho
    q = extrair_questoes([pagina], replace(FGV, questoes=1))[1]
    assert "alternativas" in q.motivos_incompleta


@pytest.mark.parametrize("termo", ["tirinha", "peça institucional", "cartum", "infográfico",
                                   "diagrama", "esquema", "fluxograma"])
def test_incompleta_figura_outros_termos(termo):
    pagina = _fgv(1, f"Observe a {termo} e assinale a opção correta sobre ela.")
    q = extrair_questoes([pagina], replace(FGV, questoes=1))[1]
    assert "figura" in q.motivos_incompleta


@pytest.mark.parametrize("frase, marcada", [
    ("Considere a tabela abaixo e assinale a opção correta.", True),
    ("Analise a tabela a seguir e assinale a opção correta.", True),
    ("Com base nas tabelas seguintes, assinale a opção correta.", True),
    ("Em um banco relacional, a tabela CLIENTE possui chave primária composta. Assinale a opção correta.",
     False),
])
def test_incompleta_tabela_ausente(frase, marcada):
    q = extrair_questoes([_fgv(1, frase)], replace(FGV, questoes=1))[1]
    assert ("figura" in q.motivos_incompleta) is marcada
