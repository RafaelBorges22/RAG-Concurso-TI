"""Responder perguntas com base nos trechos recuperados, com citações verificáveis."""

import hashlib
import json
import re
import sqlite3
import unicodedata
from dataclasses import asdict, dataclass

from rag_concursos.index.hybrid import Hit, HybridRetriever
from rag_concursos.llm.client import LLMClient
from rag_concursos.material.models import format_fonte
from rag_concursos.storage import db

RECUSA = "O material não cobre esta pergunta."

SYSTEM_PROMPT = (
    "Você é um assistente de estudo para concursos de TI. Responda em português, de forma clara e "
    "objetiva, usando SOMENTE as informações dos trechos fornecidos. Indique a fonte de cada afirmação "
    "com o número do trecho entre colchetes, por exemplo [1] ou [2][3]. Não use conhecimento externo. "
    "Se os trechos não forem suficientes para responder, responda exatamente: "
    "O material não cobre esta pergunta."
)

_REF = re.compile(r"\[(\d+)\]")


@dataclass
class Citation:
    n: int
    doc_id: int
    tema: str
    secao: str
    pagina_inicial: int
    pagina_final: int

    def label(self) -> str:
        return format_fonte(self.doc_id, self.secao, self.pagina_inicial, self.pagina_final)


@dataclass
class Answer:
    texto: str
    citacoes: list[Citation]
    recusou: bool
    sem_citacao: bool


def build_user_prompt(pergunta: str, hits: list[Hit]) -> str:
    partes = []
    for n, h in enumerate(hits, start=1):
        c = h.chunk
        partes.append(f"[{n}] ({format_fonte(c.doc_id, c.secao, c.pagina_inicial, c.pagina_final)})\n{c.texto}")
    return "Trechos:\n\n" + "\n\n".join(partes) + f"\n\nPergunta: {pergunta}"


def _normalize(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.split())


def _cache_key(pergunta: str, k: int, doc_ids: list[int] | None, secoes: list[str] | None) -> str:
    payload = json.dumps([_normalize(pergunta), sorted(doc_ids or []), sorted(secoes or []), k])
    return hashlib.sha256(payload.encode()).hexdigest()


def _citacoes(texto: str, hits: list[Hit]) -> list[Citation]:
    result: list[Citation] = []
    vistos: set[int] = set()
    for m in _REF.finditer(texto):
        n = int(m.group(1))
        if 1 <= n <= len(hits) and n not in vistos:
            vistos.add(n)
            c = hits[n - 1].chunk
            result.append(Citation(n, c.doc_id, c.tema, c.secao, c.pagina_inicial, c.pagina_final))
    return result


def answer_question(pergunta: str, retriever: HybridRetriever, llm: LLMClient, conn: sqlite3.Connection,
                    k: int = 5, doc_ids: list[int] | None = None, secoes: list[str] | None = None) -> Answer:
    key = _cache_key(pergunta, k, doc_ids, secoes)
    cached = db.cache_get(conn, key)
    if cached is not None:
        d = json.loads(cached)
        d["citacoes"] = [Citation(**c) for c in d["citacoes"]]
        return Answer(**d)

    hits = retriever.search(pergunta, k=k, doc_ids=doc_ids, secoes=secoes)
    if not hits:
        return Answer(RECUSA, [], True, False)

    texto = llm.complete(SYSTEM_PROMPT, build_user_prompt(pergunta, hits)).strip()
    citacoes = _citacoes(texto, hits)
    recusou = texto.startswith(RECUSA)
    answer = Answer(texto, citacoes, recusou, not recusou and not citacoes)
    db.cache_put(conn, key, json.dumps(asdict(answer), ensure_ascii=False))
    return answer
