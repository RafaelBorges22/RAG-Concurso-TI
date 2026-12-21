"""Banco Postgres dos testes: um só, preparado uma vez e esvaziado antes de cada teste.

O servidor vem de TEST_DATABASE_URL ou de um container `pgvector/pgvector:pg17` (testcontainers), uma vez por sessão.
"""

import os
import uuid

import psycopg

IMAGEM = "pgvector/pgvector:pg17"
BANCO = "rag_teste"

_estado: dict = {"admin": None, "container": None}


def _url_do_banco(base: str, nome: str) -> str:
    return psycopg.conninfo.make_conninfo(base, dbname=nome)


def iniciar() -> None:
    if _estado["admin"] is not None:
        return
    base = os.environ.get("TEST_DATABASE_URL")
    if not base:
        from testcontainers.postgres import PostgresContainer

        c = PostgresContainer(IMAGEM, username="rag", password="rag", dbname="postgres", driver=None)
        c.start()
        _estado["container"] = c
        base = c.get_connection_url()
    _estado["admin"] = base
    with psycopg.connect(base, autocommit=True) as a:
        a.execute(f"DROP DATABASE IF EXISTS {BANCO}")
        a.execute(f"CREATE DATABASE {BANCO}")
    from rag_concursos.storage import db

    with db.conectar(_url_do_banco(base, BANCO)) as conn:
        db.preparar(conn)


def novo_banco_url() -> str:
    """URL do banco de teste. Ele é um só (criar um banco por teste custa ~0,5 s); `limpar` o esvazia entre testes."""
    iniciar()
    return _url_do_banco(_estado["admin"], BANCO)


def novo_banco():
    """Conexão (`db.conectar`) ao banco de teste."""
    from rag_concursos.storage import db

    return db.conectar(novo_banco_url())


def limpar() -> None:
    """Esvazia todas as tabelas e zera os ids automáticos (mais rápido que recriar o banco)."""
    with psycopg.connect(novo_banco_url(), autocommit=True) as c:
        tabelas = [f"{r[0]}.{r[1]}" for r in c.execute(
            "SELECT schemaname, tablename FROM pg_tables WHERE schemaname IN ('material', 'estudo')")]
        c.execute(f"TRUNCATE {', '.join(tabelas)} RESTART IDENTITY CASCADE")


def encerrar() -> None:
    limpar()
    if _estado["container"] is not None:
        _estado["container"].stop()
