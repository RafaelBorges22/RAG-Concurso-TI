"""Persistência em SQLite: documentos, trechos, questões e cache de respostas."""

import json
import sqlite3
from pathlib import Path

from rag_concursos.material.models import ID_CONTRIBUICAO_MIN, Chunk, DocMeta, Question

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documentos (
    doc_id INTEGER PRIMARY KEY,
    tema TEXT NOT NULL,
    prioridade TEXT NOT NULL,
    questoes_levantamento INTEGER,
    arquivo TEXT NOT NULL,
    hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trechos (
    id TEXT PRIMARY KEY,
    doc_id INTEGER NOT NULL,
    tema TEXT NOT NULL,
    prioridade TEXT NOT NULL,
    secao TEXT NOT NULL,
    pagina_inicial INTEGER NOT NULL,
    pagina_final INTEGER NOT NULL,
    texto TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_trechos_doc ON trechos(doc_id);
CREATE TABLE IF NOT EXISTS questoes (
    id TEXT PRIMARY KEY,
    origem TEXT NOT NULL,
    doc_id INTEGER,
    banca TEXT,
    orgao TEXT,
    ano TEXT,
    enunciado TEXT NOT NULL,
    alternativas TEXT NOT NULL,
    gabarito TEXT,
    comentario TEXT,
    status TEXT NOT NULL,
    trechos_fonte TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cache_respostas (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL,
    criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS classificacoes (
    questao_id TEXT PRIMARY KEY,
    doc_id INTEGER,
    confianca TEXT NOT NULL,
    modelo TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lote_cache (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def get_doc_hashes(conn: sqlite3.Connection) -> dict[int, str]:
    return {r["doc_id"]: r["hash"] for r in conn.execute("SELECT doc_id, hash FROM documentos")}


def _delete(conn: sqlite3.Connection, doc_id: int) -> list[str]:
    old = [r["id"] for r in conn.execute("SELECT id FROM trechos WHERE doc_id = ?", (doc_id,))]
    conn.execute("DELETE FROM trechos WHERE doc_id = ?", (doc_id,))
    conn.execute("DELETE FROM questoes WHERE doc_id = ? AND origem = 'material'", (doc_id,))
    conn.execute("DELETE FROM documentos WHERE doc_id = ?", (doc_id,))
    return old


def _linha_questao(q: Question) -> tuple:
    return (q.id, q.origem, q.doc_id, q.banca, q.orgao, q.ano, q.enunciado,
            json.dumps(q.alternativas, ensure_ascii=False), q.gabarito, q.comentario, q.status,
            json.dumps(q.trechos_fonte))


def replace_document(conn: sqlite3.Connection, meta: DocMeta, file_hash: str,
                     chunks: list[Chunk], questions: list[Question]) -> list[str]:
    with conn:
        old = _delete(conn, meta.doc_id)
        conn.execute(
            "INSERT INTO documentos VALUES (?, ?, ?, ?, ?, ?)",
            (meta.doc_id, meta.tema, meta.prioridade, meta.questoes_levantamento, meta.arquivo, file_hash),
        )
        conn.executemany(
            "INSERT INTO trechos VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [(c.id, c.doc_id, c.tema, c.prioridade, c.secao, c.pagina_inicial, c.pagina_final, c.texto)
             for c in chunks],
        )
        conn.executemany(
            "INSERT INTO questoes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [_linha_questao(q) for q in questions],
        )
    return old


def replace_prova_questions(conn: sqlite3.Connection, prova_id: str, questoes: list[Question]) -> None:
    """Troca, numa transação, as questões de uma prova (ids `prv-{prova_id}-...`)."""
    with conn:
        conn.execute(
            "DELETE FROM questoes WHERE origem = 'prova' AND substr(id, 1, ?) = ?"
            " AND substr(id, ?) NOT GLOB '*[^0-9]*'",
            (len(f"prv-{prova_id}-"), f"prv-{prova_id}-", len(f"prv-{prova_id}-") + 1),
        )
        conn.executemany(
            "INSERT INTO questoes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [_linha_questao(q) for q in questoes],
        )


def delete_document(conn: sqlite3.Connection, doc_id: int) -> list[str]:
    with conn:
        return _delete(conn, doc_id)


def load_chunks(conn: sqlite3.Connection) -> dict[str, Chunk]:
    rows = conn.execute("SELECT * FROM trechos ORDER BY id")
    return {r["id"]: Chunk(**dict(r)) for r in rows}


def load_questions(conn: sqlite3.Connection, origem: str | None = None) -> list[Question]:
    sql, args = "SELECT * FROM questoes", ()
    if origem is not None:
        sql, args = sql + " WHERE origem = ?", (origem,)
    classificacoes = load_classificacoes(conn)
    result = []
    for r in conn.execute(sql + " ORDER BY id", args):
        d = dict(r)
        if d["origem"] == "prova" and d["id"] in classificacoes:
            d["doc_id"] = classificacoes[d["id"]]
        d["alternativas"] = json.loads(d["alternativas"])
        d["trechos_fonte"] = json.loads(d["trechos_fonte"])
        result.append(Question(**d))
    return result


def save_classificacao(conn: sqlite3.Connection, questao_id: str, doc_id: int | None,
                       confianca: str, modelo: str) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO classificacoes VALUES (?, ?, ?, ?)",
                     (questao_id, doc_id, confianca, modelo))


def load_classificacoes(conn: sqlite3.Connection) -> dict[str, int | None]:
    return {r["questao_id"]: r["doc_id"] for r in conn.execute("SELECT questao_id, doc_id FROM classificacoes")}


def cache_get(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT valor FROM cache_respostas WHERE chave = ?", (key,)).fetchone()
    return row["valor"] if row else None


def cache_put(conn: sqlite3.Connection, key: str, value: str) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO cache_respostas (chave, valor) VALUES (?, ?)", (key, value))


def cache_clear(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute("DELETE FROM cache_respostas")


def lote_get(conn: sqlite3.Connection, chave: str) -> str | None:
    """Cache dos lotes de LLM (avaliação); separado de `cache_respostas` para o `ingest` não apagá-lo."""
    row = conn.execute("SELECT valor FROM lote_cache WHERE chave = ?", (chave,)).fetchone()
    return row["valor"] if row else None


def lote_put(conn: sqlite3.Connection, chave: str, valor: str) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO lote_cache VALUES (?, ?)", (chave, valor))


def load_temas(conn: sqlite3.Connection) -> dict[int, tuple[str, str]]:
    """`doc_id → (tema, prioridade)` dos DOCs ingeridos (contribuições de visitantes não são temas)."""
    return {r["doc_id"]: (r["tema"], r["prioridade"])
            for r in conn.execute("SELECT doc_id, tema, prioridade FROM documentos WHERE doc_id < ? ORDER BY doc_id",
                                  (ID_CONTRIBUICAO_MIN,))}
