"""Traz para o Postgres o que só existe nos `.db` antigos do SQLite.

Do `rag.db`: questões de provas importadas (os PDFs só existem na máquina do dono), classificações e cache de lotes da
avaliação. Do `desempenho.db`: simulados, respostas e fila de revisão, com os mesmos ids. Documentos, trechos e
questões do material ficam de fora: o `rag ingest` refaz. Os `.db` são abertos só para leitura (`mode=ro`).
"""

import json
import sqlite3
from pathlib import Path

from psycopg import sql
from psycopg.types.json import Jsonb

from rag_concursos.storage.db import Conexao


class MigracaoRecusada(Exception):
    """O destino já tem histórico de estudo: migrar de novo duplicaria ou misturaria respostas."""


def _jsonb(texto: str) -> Jsonb:
    return Jsonb(json.loads(texto))


# tabela de destino -> (arquivo de origem, SELECT no SQLite, conversão da linha, colunas, ON CONFLICT, ids automáticos)
_TABELAS: list[tuple[str, str, str, object, str, bool]] = [
    ("questoes", "rag",
     "SELECT id, origem, doc_id, banca, orgao, ano, enunciado, alternativas, gabarito, comentario, status,"
     " trechos_fonte FROM questoes WHERE origem = 'prova' ORDER BY id",
     lambda r: (*r[:7], _jsonb(r[7]), r[8], r[9], r[10], _jsonb(r[11])),
     "ON CONFLICT (id) DO NOTHING", False),
    ("classificacoes", "rag", "SELECT questao_id, doc_id, confianca, modelo FROM classificacoes ORDER BY questao_id",
     tuple, "ON CONFLICT (questao_id) DO NOTHING", False),
    ("lote_cache", "rag", "SELECT chave, valor FROM lote_cache ORDER BY chave",
     tuple, "ON CONFLICT (chave) DO NOTHING", False),
    ("simulados", "desempenho", "SELECT id, criado_em, filtros FROM simulados ORDER BY id",
     lambda r: (r[0], r[1], _jsonb(r[2])), "", True),
    ("simulado_questoes", "desempenho",
     "SELECT simulado_id, ordem, questao_id FROM simulado_questoes ORDER BY simulado_id, ordem", tuple, "", False),
    ("respostas", "desempenho",
     "SELECT id, simulado_id, questao_id, alternativa, correta, respondido_em FROM respostas ORDER BY id",
     lambda r: (r[0], r[1], r[2], r[3], bool(r[4]), r[5]), "", True),
    ("revisao", "desempenho", "SELECT questao_id, acertos_seguidos, ultima_tentativa FROM revisao ORDER BY questao_id",
     tuple, "", False),
]


def _abrir(caminho: Path) -> sqlite3.Connection | None:
    if not Path(caminho).is_file():
        return None
    return sqlite3.connect(Path(caminho).resolve().as_uri() + "?mode=ro", uri=True)  # só leitura: nunca altera o .db


def _tem_tabela(origem: sqlite3.Connection, tabela: str) -> bool:
    return origem.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (tabela,)).fetchone() \
        is not None


def _contar(conn: Conexao, tabela: str) -> int:
    return conn.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(tabela))).fetchone()["n"]


def migrar(rag_db: Path, desempenho_db: Path, conn: Conexao) -> dict[str, int]:
    """Copia tudo numa transação e devolve quantas linhas entraram em cada tabela. Arquivo ausente = pula a parte."""
    origens = {"rag": _abrir(rag_db), "desempenho": _abrir(desempenho_db)}
    try:
        contagens: dict[str, int] = {}
        with conn.transaction():
            conn.execute("LOCK TABLE estudo.simulados, estudo.respostas IN SHARE ROW EXCLUSIVE MODE")
            if conn.execute("SELECT EXISTS (SELECT 1 FROM estudo.simulados) OR EXISTS (SELECT 1 FROM estudo.respostas)"
                            " AS tem").fetchone()["tem"]:
                raise MigracaoRecusada("O banco já tem histórico de estudo (simulados ou respostas); nada foi copiado.")
            for tabela, arquivo, consulta, converter, conflito, ids in _TABELAS:
                origem = origens[arquivo]
                if origem is None or not _tem_tabela(origem, tabela):
                    contagens[tabela] = 0
                    continue
                linhas = [converter(r) for r in origem.execute(consulta)]
                antes = _contar(conn, tabela)
                if linhas:
                    marcadores = sql.SQL(", ").join(sql.Placeholder() * len(linhas[0]))
                    comando = sql.SQL("INSERT INTO {} {} VALUES ({}) {}").format(
                        sql.Identifier(tabela), sql.SQL("OVERRIDING SYSTEM VALUE" if ids else ""), marcadores,
                        sql.SQL(conflito))
                    with conn.cursor() as cur:
                        cur.executemany(comando, linhas)
                if ids:
                    conn.execute(sql.SQL(
                        "SELECT setval(pg_get_serial_sequence({nome}, 'id'), m) FROM (SELECT max(id) AS m FROM {t}) x"
                        " WHERE m IS NOT NULL").format(nome=sql.Literal(f"estudo.{tabela}"), t=sql.Identifier(tabela)))
                contagens[tabela] = _contar(conn, tabela) - antes
        return contagens
    finally:
        for origem in origens.values():
            if origem is not None:
                origem.close()
