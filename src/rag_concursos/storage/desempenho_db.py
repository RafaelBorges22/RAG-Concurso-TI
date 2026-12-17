"""Histórico de estudo em SQLite: simulados, respostas e fila de revisão (banco separado de `rag.db`)."""

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS simulados (
    id INTEGER PRIMARY KEY AUTOINCREMENT, criado_em TEXT NOT NULL, filtros TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS simulado_questoes (
    simulado_id INTEGER NOT NULL REFERENCES simulados(id), ordem INTEGER NOT NULL,
    questao_id TEXT NOT NULL, PRIMARY KEY (simulado_id, ordem));
CREATE TABLE IF NOT EXISTS respostas (
    id INTEGER PRIMARY KEY AUTOINCREMENT, simulado_id INTEGER REFERENCES simulados(id),
    questao_id TEXT NOT NULL, alternativa TEXT NOT NULL, correta INTEGER NOT NULL,
    respondido_em TEXT NOT NULL, UNIQUE (simulado_id, questao_id));
CREATE TABLE IF NOT EXISTS revisao (
    questao_id TEXT PRIMARY KEY, acertos_seguidos INTEGER NOT NULL, ultima_tentativa TEXT NOT NULL);
"""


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


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(_SCHEMA)
    return conn


def _simulado(conn: sqlite3.Connection, r: sqlite3.Row) -> SimuladoRow:
    ids = [x["questao_id"] for x in conn.execute(
        "SELECT questao_id FROM simulado_questoes WHERE simulado_id = ? ORDER BY ordem", (r["id"],))]
    return SimuladoRow(r["id"], r["criado_em"], json.loads(r["filtros"]), ids)


def criar_simulado(conn: sqlite3.Connection, filtros: dict, questao_ids: list[str], agora: str) -> int:
    with conn:
        cur = conn.execute("INSERT INTO simulados (criado_em, filtros) VALUES (?, ?)",
                           (agora, json.dumps(filtros, ensure_ascii=False)))
        sid = cur.lastrowid
        conn.executemany("INSERT INTO simulado_questoes VALUES (?, ?, ?)",
                         [(sid, i, q) for i, q in enumerate(questao_ids)])
    return sid


def carregar_simulado(conn: sqlite3.Connection, simulado_id: int) -> SimuladoRow | None:
    r = conn.execute("SELECT * FROM simulados WHERE id = ?", (simulado_id,)).fetchone()
    return _simulado(conn, r) if r else None


def listar_simulados(conn: sqlite3.Connection) -> list[SimuladoRow]:
    return [_simulado(conn, r) for r in conn.execute("SELECT * FROM simulados ORDER BY id").fetchall()]


def inserir_resposta(conn: sqlite3.Connection, simulado_id: int | None, questao_id: str,
                     alternativa: str, correta: bool, agora: str) -> int:
    """Não faz commit: quem chama agrupa resposta e revisão com `with conn:`."""
    cur = conn.execute(
        "INSERT INTO respostas (simulado_id, questao_id, alternativa, correta, respondido_em)"
        " VALUES (?, ?, ?, ?, ?)", (simulado_id, questao_id, alternativa, int(correta), agora))
    return cur.lastrowid


def listar_respostas(conn: sqlite3.Connection, simulado_id: int | None = None) -> list[RespostaRow]:
    sql, args = "SELECT * FROM respostas", ()
    if simulado_id is not None:
        sql, args = sql + " WHERE simulado_id = ?", (simulado_id,)
    return [RespostaRow(r["id"], r["simulado_id"], r["questao_id"], r["alternativa"],
                        bool(r["correta"]), r["respondido_em"])
            for r in conn.execute(sql + " ORDER BY id", args)]


def revisao_get(conn: sqlite3.Connection, questao_id: str) -> int | None:
    r = conn.execute("SELECT acertos_seguidos FROM revisao WHERE questao_id = ?", (questao_id,)).fetchone()
    return r["acertos_seguidos"] if r else None


def revisao_set(conn: sqlite3.Connection, questao_id: str, acertos_seguidos: int, agora: str) -> None:
    conn.execute("INSERT OR REPLACE INTO revisao VALUES (?, ?, ?)", (questao_id, acertos_seguidos, agora))


def revisao_remover(conn: sqlite3.Connection, questao_id: str) -> None:
    conn.execute("DELETE FROM revisao WHERE questao_id = ?", (questao_id,))


def revisao_listar(conn: sqlite3.Connection) -> list[RevisaoRow]:
    return [RevisaoRow(r["questao_id"], r["acertos_seguidos"], r["ultima_tentativa"])
            for r in conn.execute("SELECT * FROM revisao ORDER BY ultima_tentativa, questao_id")]
