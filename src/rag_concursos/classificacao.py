"""Classificação das questões de prova no tema (DOC) mais adequado, com o LLM."""

import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from rag_concursos.storage.db import Conexao
from rag_concursos.llm.client import LLMClient, LLMUnavailable
from rag_concursos.storage import db

SYSTEM = (
    "Você classifica questões de concurso de TI no tema mais adequado de uma lista. "
    'Responda só com JSON: {"doc": <número do DOC ou 0 se nenhum servir>, '
    '"confianca": "alta"|"media"|"baixa"}'
)
MAX_ENUNCIADO = 1500
_CONFIANCAS = ("alta", "media", "baixa")


@dataclass(frozen=True)
class ResumoClassificacao:
    feitas: int
    pendentes: int
    geral: int
    interrompido: bool
    motivo: str | None = None


def _temas(conn: Conexao) -> dict[int, str]:
    """Só os DOCs do material: contribuições de visitantes não são temas (e o título delas não vai ao prompt)."""
    return {doc_id: tema for doc_id, (tema, _prioridade) in db.load_temas(conn).items()}


def montar_prompt(temas: dict[int, str], enunciado: str, alternativas: dict[str, str]) -> str:
    lista = "\n".join(f"DOC {n:02d} – {t}" for n, t in temas.items())
    alts = "\n".join(f"{letra}) {texto}" for letra, texto in alternativas.items())
    return f"Temas:\n{lista}\n\nEnunciado:\n{enunciado[:MAX_ENUNCIADO]}\n\nAlternativas:\n{alts}"


def _sem_acento(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().strip()


def interpretar(resposta: str, validos: set[int]) -> tuple[int | None, str]:
    """Devolve (doc_id ou None=Geral, confiança normalizada ou 'invalida')."""
    m = re.search(r"\{.*?\}", resposta, re.DOTALL)
    try:
        dado = json.loads(m.group(0)) if m else None
        doc = dado["doc"]
        confianca = _sem_acento(str(dado["confianca"]))
    except (ValueError, KeyError, TypeError):
        return None, "invalida"
    if confianca not in _CONFIANCAS:
        return None, "invalida"
    if isinstance(doc, bool) or not isinstance(doc, int) or doc not in validos or confianca == "baixa":
        return None, confianca
    return doc, confianca


def classificar_pendentes(conn: Conexao, llm: LLMClient, modelo: str,
                          limite: int | None = None,
                          progresso: Callable[[int, int], None] | None = None) -> ResumoClassificacao:
    temas = _temas(conn)
    if not temas:  # sem temas, toda questão viraria Geral para sempre (e gastaria cota à toa)
        raise ValueError("Nenhum documento ingerido. Rode `rag ingest` primeiro.")
    validos = set(temas)
    feitas_ids = set(db.load_classificacoes(conn))
    pendentes = [q for q in db.load_questions(conn, "prova")
                 if q.status != "incompleta" and q.id not in feitas_ids]
    lote = pendentes if limite is None else pendentes[:max(limite, 0)]
    feitas = geral = 0
    interrompido = False
    motivo = None
    for q in lote:
        try:
            resposta = llm.complete(SYSTEM, montar_prompt(temas, q.enunciado, q.alternativas))
        except LLMUnavailable as e:
            interrompido = True
            motivo = f"{q.id}: {e}"
            break
        doc_id, confianca = interpretar(resposta, validos)
        db.save_classificacao(conn, q.id, doc_id, confianca, modelo)
        feitas += 1
        geral += doc_id is None
        if progresso:
            progresso(feitas, len(lote))
    return ResumoClassificacao(feitas, len(pendentes) - feitas, geral, interrompido, motivo)
