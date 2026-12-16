"""Linha de comando: rag ingest | buscar | perguntar."""

import sys
from typing import Annotated, Optional

import typer

from rag_concursos.config import Settings
from rag_concursos.index.embedder import E5Embedder, Embedder
from rag_concursos.index.hybrid import build_retriever
from rag_concursos.ingest import ingest_documents
from rag_concursos.material.models import format_fonte
from rag_concursos.storage import db

app = typer.Typer(help="RAG de estudo para concursos de TI.", no_args_is_help=True)

DocOpt = Annotated[Optional[list[int]], typer.Option("--doc", help="Filtra por número do DOC (repetível).")]
SecaoOpt = Annotated[Optional[list[str]], typer.Option("--secao", help="Filtra por seção (repetível).")]


def make_embedder(settings: Settings) -> Embedder:
    return E5Embedder(settings.embedding_model)


def _utf8() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            pass


def _erro(msg: str) -> typer.Exit:
    typer.secho(msg, fg=typer.colors.RED)
    return typer.Exit(2)


@app.command()
def ingest() -> None:
    """Lê os PDFs de Documents/ e atualiza o banco e o índice."""
    _utf8()
    s = Settings()
    conn = db.connect(s.db_path)
    rep = ingest_documents(s.docs_dir, conn, make_embedder(s), s.index_dir)
    trechos = len(db.load_chunks(conn))
    questoes = len(db.load_questions(conn, "material"))
    typer.echo(f"Processados: {len(rep.processados)}, ignorados: {len(rep.ignorados)}, "
               f"removidos: {len(rep.removidos)}, trechos: {trechos}, questões: {questoes}")


@app.command()
def buscar(pergunta: str, doc: DocOpt = None, secao: SecaoOpt = None,
           k: Annotated[int, typer.Option(help="Quantidade de trechos.")] = 5) -> None:
    """Mostra os trechos que a busca híbrida encontra (sem LLM)."""
    _utf8()
    s = Settings()
    try:
        retriever = build_retriever(db.connect(s.db_path), s.index_dir, make_embedder(s))
    except RuntimeError as e:
        raise _erro(str(e))
    hits = retriever.search(pergunta, k=k, doc_ids=doc, secoes=secao)
    if not hits:
        typer.echo("Nenhum trecho encontrado.")
    for n, h in enumerate(hits, start=1):
        c = h.chunk
        typer.echo(f"[{n}] {format_fonte(c.doc_id, c.secao, c.pagina_inicial, c.pagina_final)} ({h.score:.4f})")
        typer.echo(f"    {c.texto[:300]}\n")
