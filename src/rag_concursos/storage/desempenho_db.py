"""Histórico de estudo (schema `estudo` do Postgres): simulados, respostas e fila de revisão."""

from dataclasses import dataclass
from datetime import datetime, timezone

from psycopg.types.json import Jsonb

from rag_concursos.storage.db import Conexao



@dataclass(frozen=True)
class SimuladoRow:
    id: int
    criado_em: str
    filtros: dict
    questao_ids: list[str]


@dataclass(frozen=True)
class RespostaRow:
    id: int
    simulado_id: int | None
    questao_id: str
    alternativa: str
    correta: bool
    respondido_em: str


@dataclass(frozen=True)
class RevisaoRow:
    questao_id: str
    acertos_seguidos: int
    ultima_tentativa: str


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _simulado(conn: Conexao, r: dict) -> SimuladoRow:
    ids = [x["questao_id"] for x in conn.execute(
        "SELECT questao_id FROM simulado_questoes WHERE simulado_id = %s ORDER BY ordem", (r["id"],))]
    return SimuladoRow(r["id"], r["criado_em"], r["filtros"], ids)


def criar_simulado(conn: Conexao, filtros: dict, questao_ids: list[str], agora: str) -> int:
    with conn.transaction(), conn.cursor() as cur:
        sid = cur.execute("INSERT INTO simulados (criado_em, filtros) VALUES (%s, %s) RETURNING id",
                          (agora, Jsonb(filtros))).fetchone()["id"]
        cur.executemany("INSERT INTO simulado_questoes VALUES (%s, %s, %s)",
                        [(sid, i, q) for i, q in enumerate(questao_ids)])
    return sid


def carregar_simulado(conn: Conexao, simulado_id: int) -> SimuladoRow | None:
    r = conn.execute("SELECT * FROM simulados WHERE id = %s", (simulado_id,)).fetchone()
    return _simulado(conn, r) if r else None


def listar_simulados(conn: Conexao) -> list[SimuladoRow]:
    return [_simulado(conn, r) for r in conn.execute("SELECT * FROM simulados ORDER BY id").fetchall()]


def inserir_resposta(conn: Conexao, simulado_id: int | None, questao_id: str,
                     alternativa: str, correta: bool, agora: str) -> int:
    """Quem chama agrupa resposta e revisão com `with conn.transaction():`."""
    return conn.execute(
        "INSERT INTO respostas (simulado_id, questao_id, alternativa, correta, respondido_em)"
        " VALUES (%s, %s, %s, %s, %s) RETURNING id", (simulado_id, questao_id, alternativa, correta, agora),
    ).fetchone()["id"]


def listar_respostas(conn: Conexao, simulado_id: int | None = None) -> list[RespostaRow]:
    sql, args = "SELECT * FROM respostas", ()
    if simulado_id is not None:
        sql, args = sql + " WHERE simulado_id = %s", (simulado_id,)
    return [RespostaRow(r["id"], r["simulado_id"], r["questao_id"], r["alternativa"],
                        bool(r["correta"]), r["respondido_em"])
            for r in conn.execute(sql + " ORDER BY id", args)]


def revisao_get(conn: Conexao, questao_id: str) -> int | None:
    r = conn.execute("SELECT acertos_seguidos FROM revisao WHERE questao_id = %s", (questao_id,)).fetchone()
    return r["acertos_seguidos"] if r else None


def revisao_set(conn: Conexao, questao_id: str, acertos_seguidos: int, agora: str) -> None:
    conn.execute("INSERT INTO revisao VALUES (%s, %s, %s) ON CONFLICT (questao_id) DO UPDATE"
                 " SET acertos_seguidos = EXCLUDED.acertos_seguidos, ultima_tentativa = EXCLUDED.ultima_tentativa",
                 (questao_id, acertos_seguidos, agora))


def revisao_remover(conn: Conexao, questao_id: str) -> None:
    conn.execute("DELETE FROM revisao WHERE questao_id = %s", (questao_id,))


def revisao_listar(conn: Conexao) -> list[RevisaoRow]:
    return [RevisaoRow(r["questao_id"], r["acertos_seguidos"], r["ultima_tentativa"])
            for r in conn.execute("SELECT * FROM revisao ORDER BY ultima_tentativa, questao_id")]
