"""Desempenho de estudo: acerto por tema e banca, histórico por simulado e sugestão de foco (função pura)."""

from dataclasses import dataclass

from rag_concursos.estudo.selecao import elegivel
from rag_concursos.material.models import Question
from rag_concursos.storage.desempenho_db import RespostaRow, SimuladoRow

PESO_PRIORIDADE = {"A": 3, "M": 2, "B": 1}
MIN_RESPOSTAS_FOCO = 5
LIMIAR_FOCO = 0.8
MAX_FOCO = 5


def _taxa(acertos: int, respondidas: int) -> float | None:
    return acertos / respondidas if respondidas else None


@dataclass(frozen=True)
class LinhaTema:
    doc_id: int | None
    tema: str
    prioridade: str | None
    respondidas: int
    acertos: int

    @property
    def taxa(self) -> float | None:
        return _taxa(self.acertos, self.respondidas)


@dataclass(frozen=True)
class LinhaBanca:
    banca: str
    respondidas: int
    acertos: int

    @property
    def taxa(self) -> float | None:
        return _taxa(self.acertos, self.respondidas)


@dataclass(frozen=True)
class LinhaSimulado:
    id: int
    criado_em: str
    total: int
    respondidas: int
    acertos: int

    @property
    def taxa(self) -> float | None:
        return _taxa(self.acertos, self.respondidas)


@dataclass(frozen=True)
class ItemFoco:
    doc_id: int
    tema: str
    prioridade: str
    respondidas: int
    taxa: float
    score: float


@dataclass(frozen=True)
class Desempenho:
    respondidas: int
    acertos: int
    por_tema: list[LinhaTema]
    por_banca: list[LinhaBanca]
    historico: list[LinhaSimulado]
    foco: list[ItemFoco]
    nao_praticados: list[LinhaTema]


def _letra(prioridade: str | None) -> str | None:
    """Primeira letra do texto de prioridade (`"A (se houver discursiva)"` → `"A"`)."""
    texto = (prioridade or "").strip()
    return texto[0].upper() if texto else None


def acertou(resposta: RespostaRow, questao: Question) -> bool:
    """Acerto derivado do gabarito atual (que pode ter mudado, p. ex. preliminar → definitivo).

    O `correta` gravado só vale quando a questão não tem gabarito agora.
    """
    if questao.gabarito is None:
        return resposta.correta
    return resposta.alternativa == questao.gabarito


def calcular(respostas: list[RespostaRow], simulados: list[SimuladoRow],
             questoes: dict[str, Question], temas: dict[int, tuple[str, str]]) -> Desempenho:
    validas = [r for r in respostas if r.questao_id in questoes]

    def _contar(rs: list[RespostaRow]) -> tuple[int, int]:
        return len(rs), sum(1 for r in rs if acertou(r, questoes[r.questao_id]))

    total, acertos = _contar(validas)

    por_doc: dict[int | None, list[RespostaRow]] = {}
    por_banca: dict[str, list[RespostaRow]] = {}
    for r in validas:
        q = questoes[r.questao_id]
        por_doc.setdefault(q.doc_id, []).append(r)
        por_banca.setdefault(q.banca or "Sem banca", []).append(r)

    linhas_tema = []
    for doc_id in sorted(d for d in por_doc if d is not None) + ([None] if None in por_doc else []):
        n, ac = _contar(por_doc[doc_id])
        if doc_id is None:
            linhas_tema.append(LinhaTema(None, "Geral", None, n, ac))
        elif doc_id in temas:
            linhas_tema.append(LinhaTema(doc_id, temas[doc_id][0], _letra(temas[doc_id][1]), n, ac))
        else:
            linhas_tema.append(LinhaTema(doc_id, f"DOC {doc_id:02d}", None, n, ac))

    linhas_banca = [LinhaBanca(b, *_contar(rs)) for b, rs in sorted(por_banca.items())]

    historico = []
    for s in sorted(simulados, key=lambda s: s.id):
        n, ac = _contar([r for r in validas if r.simulado_id == s.id])
        historico.append(LinhaSimulado(s.id, s.criado_em, len(s.questao_ids), n, ac))

    foco = []
    for t in linhas_tema:
        if t.doc_id is None or t.prioridade not in PESO_PRIORIDADE:
            continue
        if t.respondidas >= MIN_RESPOSTAS_FOCO and t.taxa < LIMIAR_FOCO:
            score = (1 - t.taxa) * PESO_PRIORIDADE[t.prioridade]
            foco.append(ItemFoco(t.doc_id, t.tema, t.prioridade, t.respondidas, t.taxa, score))
    foco.sort(key=lambda i: (-i.score, i.doc_id))

    com_elegivel = {q.doc_id for q in questoes.values() if elegivel(q)}
    feitas = {t.doc_id: t for t in linhas_tema}
    nao_praticados = []
    for doc_id in sorted(temas):
        nome, prioridade = temas[doc_id]
        atual = feitas.get(doc_id)
        n = atual.respondidas if atual else 0
        if _letra(prioridade) == "A" and n < MIN_RESPOSTAS_FOCO and doc_id in com_elegivel:
            nao_praticados.append(LinhaTema(doc_id, nome, "A", n, atual.acertos if atual else 0))

    return Desempenho(total, acertos, linhas_tema, linhas_banca, historico,
                      foco[:MAX_FOCO], nao_praticados)
