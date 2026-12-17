"""Seleção das questões de um simulado (funções puras, sem banco nem I/O)."""

import math
import random
from dataclasses import dataclass

from rag_concursos.material.models import Question

MAX_QUANTIDADE = 100
STATUS_ELEGIVEIS = {"ok", "preliminar"}


@dataclass(frozen=True)
class Filtros:
    doc_ids: tuple[int, ...] | None = None
    bancas: tuple[str, ...] | None = None
    origens: tuple[str, ...] | None = None
    quantidade: int = 10
    distribuicao_real: bool = False
    somente_revisao: bool = False

    def to_dict(self) -> dict:
        """Dicionário serializável em JSON (tuplas viram listas)."""
        return {
            "doc_ids": list(self.doc_ids) if self.doc_ids is not None else None,
            "bancas": list(self.bancas) if self.bancas is not None else None,
            "origens": list(self.origens) if self.origens is not None else None,
            "quantidade": self.quantidade,
            "distribuicao_real": self.distribuicao_real,
            "somente_revisao": self.somente_revisao,
        }


def elegivel(q: Question) -> bool:
    """Status ok/preliminar, com gabarito presente entre as alternativas."""
    return q.status in STATUS_ELEGIVEIS and q.gabarito is not None and q.gabarito in q.alternativas


def distribuicao_real(questoes: list[Question]) -> dict[int, float]:
    """Proporção por DOC entre as questões de prova (de qualquer status)."""
    contagem: dict[int, int] = {}
    for q in questoes:
        if q.origem == "prova" and q.doc_id is not None:
            contagem[q.doc_id] = contagem.get(q.doc_id, 0) + 1
    total = sum(contagem.values())
    if not total:
        return {}
    return {doc: n / total for doc, n in sorted(contagem.items())}


def cotas(distribuicao: dict[int, float], n: int) -> dict[int, int]:
    """Cotas por maior resto; empate no resto vai para o menor doc_id."""
    base = {doc: math.floor(p * n + 1e-9) for doc, p in distribuicao.items()}
    sobra = n - sum(base.values())
    restos = sorted(distribuicao, key=lambda doc: (-(distribuicao[doc] * n - base[doc]), doc))
    for doc in restos[: max(sobra, 0)]:
        base[doc] += 1
    return base


def _passa_filtros(q: Question, f: Filtros) -> bool:
    if not elegivel(q):
        return False
    if f.doc_ids is not None and q.doc_id not in f.doc_ids:
        return False
    if f.bancas is not None and (q.banca or "").casefold() not in {b.casefold() for b in f.bancas}:
        return False
    if f.origens is not None and q.origem not in f.origens:
        return False
    return True


def _ordenar(pool: list[Question], respondidas: set[str], rng: random.Random) -> list[Question]:
    """Não respondidas primeiro; cada grupo embaralhado."""
    novas = [q for q in pool if q.id not in respondidas]
    velhas = [q for q in pool if q.id in respondidas]
    rng.shuffle(novas)
    rng.shuffle(velhas)
    return novas + velhas


def selecionar(
    questoes: list[Question],
    filtros: Filtros,
    respondidas: set[str],
    em_revisao: list[str],
    rng: random.Random,
) -> list[Question]:
    """Escolhe as questões de um simulado conforme os filtros."""
    n = filtros.quantidade
    if not 1 <= n <= MAX_QUANTIDADE:
        raise ValueError(f"Quantidade deve estar entre 1 e {MAX_QUANTIDADE}.")
    filtradas = [q for q in questoes if _passa_filtros(q, filtros)]

    if filtros.somente_revisao:
        por_id = {q.id: q for q in filtradas}
        escolhidas = [por_id[i] for i in dict.fromkeys(em_revisao) if i in por_id][:n]
    else:
        escolhidas = _escolher(questoes, filtradas, filtros, respondidas, rng)
    if not escolhidas:
        raise ValueError("Nenhuma questão atende aos filtros.")
    return escolhidas


def _escolher(
    questoes: list[Question],
    filtradas: list[Question],
    filtros: Filtros,
    respondidas: set[str],
    rng: random.Random,
) -> list[Question]:
    n = filtros.quantidade
    dist = distribuicao_real(questoes) if filtros.distribuicao_real else {}
    if filtros.doc_ids is not None:
        dist = {d: p for d, p in dist.items() if d in filtros.doc_ids}
    total = sum(dist.values())
    if not total:
        return _ordenar(filtradas, respondidas, rng)[:n]
    dist = {d: p / total for d, p in dist.items()}

    escolhidas: list[Question] = []
    usadas: set[str] = set()
    for doc, cota in cotas(dist, n).items():
        pool = [q for q in filtradas if q.doc_id == doc]
        for q in _ordenar(pool, respondidas, rng)[:cota]:
            escolhidas.append(q)
            usadas.add(q.id)
    if len(escolhidas) < n:
        resto = [q for q in filtradas if q.id not in usadas]
        escolhidas += _ordenar(resto, respondidas, rng)[: n - len(escolhidas)]
    rng.shuffle(escolhidas)
    return escolhidas
