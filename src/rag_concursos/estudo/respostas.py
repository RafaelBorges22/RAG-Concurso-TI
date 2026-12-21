"""Registro de respostas e regra da lista de revisão (erro entra; 2 acertos seguidos saem)."""

from dataclasses import dataclass

import psycopg

from rag_concursos.estudo.selecao import elegivel
from rag_concursos.material.models import Question
from rag_concursos.storage import desempenho_db as ddb
from rag_concursos.storage.db import Conexao
from rag_concursos.storage.desempenho_db import RevisaoRow

ACERTOS_PARA_SAIR = 2


class RespostaInvalida(ValueError):
    """Resposta recusada (letra inválida, questão não elegível ou fora do simulado)."""


class RespostaDuplicada(ValueError):
    """A questão já foi respondida neste simulado."""


@dataclass(frozen=True)
class ResultadoResposta:
    questao_id: str
    alternativa: str
    correta: bool
    gabarito: str | None  # None se a questão perdeu o gabarito (ex.: virou incompleta)
    comentario: str | None
    status: str
    em_revisao: bool
    acertos_seguidos: int


def registrar_resposta(conn: Conexao, q: Question, alternativa: str,
                       simulado_id: int | None, agora: str) -> ResultadoResposta:
    """Grava a resposta e atualiza a revisão numa única transação."""
    letra = alternativa.strip().upper()
    if not elegivel(q):
        raise RespostaInvalida("Questão não elegível para resposta.")
    if letra not in q.alternativas:
        raise RespostaInvalida("Alternativa inválida para esta questão.")
    if simulado_id is not None:
        simulado = ddb.carregar_simulado(conn, simulado_id)
        if simulado is None:
            raise RespostaInvalida("Simulado inexistente.")
        if q.id not in simulado.questao_ids:
            raise RespostaInvalida("A questão não pertence a este simulado.")

    correta = letra == q.gabarito
    try:
        with conn.transaction():
            ddb.inserir_resposta(conn, simulado_id, q.id, letra, correta, agora)
            atual = ddb.revisao_get(conn, q.id)
            if not correta:
                ddb.revisao_set(conn, q.id, 0, agora)
                em_revisao, acertos = True, 0
            elif atual is None:
                em_revisao, acertos = False, 0
            elif atual + 1 >= ACERTOS_PARA_SAIR:
                ddb.revisao_remover(conn, q.id)
                em_revisao, acertos = False, ACERTOS_PARA_SAIR
            else:
                ddb.revisao_set(conn, q.id, atual + 1, agora)
                em_revisao, acertos = True, atual + 1
    except psycopg.errors.UniqueViolation as e:
        raise RespostaDuplicada("Questão já respondida neste simulado.") from e

    return ResultadoResposta(q.id, letra, correta, q.gabarito, q.comentario, q.status,
                             em_revisao, acertos)


def questoes_em_revisao(conn: Conexao,
                        questoes: dict[str, Question]) -> list[tuple[Question, RevisaoRow]]:
    """Questões da revisão que ainda existem e são elegíveis, na ordem da fila."""
    saida = []
    for row in ddb.revisao_listar(conn):
        q = questoes.get(row.questao_id)
        if q is not None and elegivel(q):
            saida.append((q, row))
    return saida
