"""Linha de comando: rag ingest | buscar | perguntar."""

import sys
from typing import Annotated, Optional

import typer

from rag_concursos.answer import answer_question
from rag_concursos.config import Settings
from rag_concursos.llm.client import LLMClient, LLMUnavailable, build_llm
from rag_concursos.index.embedder import E5Embedder, Embedder
from rag_concursos.index.hybrid import build_retriever
from rag_concursos.ingest import ingest_documents
from rag_concursos.material.models import SECOES, format_fonte
from rag_concursos.storage import db
from rag_concursos.texto import normalizar

app = typer.Typer(help="RAG de estudo para concursos de TI.", no_args_is_help=True)

DocOpt = Annotated[Optional[list[int]], typer.Option("--doc", help="Filtra por número do DOC (repetível).")]
SecaoOpt = Annotated[Optional[list[str]], typer.Option("--secao", help="Filtra por seção (repetível).")]


def make_embedder(settings: Settings) -> Embedder:
    return E5Embedder(settings.embedding_model)


def make_llm(settings: Settings) -> LLMClient:
    return build_llm(settings)


def _utf8() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            pass


def _erro(msg: str) -> typer.Exit:
    typer.secho(msg, fg=typer.colors.RED)
    return typer.Exit(2)


def _validar_secoes(secoes: list[str] | None) -> None:
    validas = ("Introdução",) + SECOES
    conhecidas = {normalizar(v) for v in validas}
    for s in secoes or []:
        if normalizar(s) not in conhecidas:
            raise _erro(f"Seção desconhecida: {s!r}. Use uma destas: " + ", ".join(validas))


@app.command()
def ingest() -> None:
    """Lê os PDFs de Documents/ e atualiza o banco e o índice."""
    _utf8()
    s = Settings()
    conn = db.connect(s.db_path)
    rep = ingest_documents(s.docs_dir, conn, make_embedder(s), s.index_dir)
    for erro in rep.erros:
        typer.secho(f"Erro ao ler {erro}", fg=typer.colors.RED)
    trechos = len(db.load_chunks(conn))
    questoes = len(db.load_questions(conn, "material"))
    typer.echo(f"Processados: {len(rep.processados)}, ignorados: {len(rep.ignorados)}, "
               f"removidos: {len(rep.removidos)}, trechos: {trechos}, questões: {questoes}")


@app.command()
def buscar(pergunta: str, doc: DocOpt = None, secao: SecaoOpt = None,
           k: Annotated[int, typer.Option(help="Quantidade de trechos.")] = 5) -> None:
    """Mostra os trechos que a busca híbrida encontra (sem LLM)."""
    _utf8()
    _validar_secoes(secao)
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


@app.command()
def perguntar(pergunta: str, doc: DocOpt = None, secao: SecaoOpt = None) -> None:
    """Responde com base no material, citando as fontes."""
    _utf8()
    _validar_secoes(secao)
    s = Settings()
    conn = db.connect(s.db_path)
    try:
        retriever = build_retriever(conn, s.index_dir, make_embedder(s))
        llm = make_llm(s)
        resposta = answer_question(pergunta, retriever, llm, conn, k=s.top_k, doc_ids=doc, secoes=secao)
    except (RuntimeError, LLMUnavailable) as e:
        raise _erro(str(e))
    typer.echo(resposta.texto)
    if resposta.citacoes:
        typer.echo("\nFontes:")
        for c in resposta.citacoes:
            typer.echo(f"  [{c.n}] {c.label()}")
    if resposta.sem_citacao:
        typer.secho("\nAtenção: a resposta não citou nenhum trecho; confira no material.", fg=typer.colors.YELLOW)
