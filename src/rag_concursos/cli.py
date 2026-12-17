"""Linha de comando: rag ingest | buscar | perguntar | importar-provas | classificar | avaliar."""

import re
import sys
from datetime import date
from pathlib import Path
from typing import Annotated, Optional

import typer
from pypdf.errors import PyPdfError

from rag_concursos.answer import answer_question
from rag_concursos.avaliacao import avaliar, render_markdown
from rag_concursos.classificacao import classificar_pendentes
from rag_concursos.config import Settings
from rag_concursos.llm.client import LLMClient, LLMUnavailable, build_llm
from rag_concursos.index.embedder import E5Embedder, Embedder
from rag_concursos.index.hybrid import build_retriever
from rag_concursos.ingest import ingest_documents
from rag_concursos.material.models import SECOES, format_fonte
from rag_concursos.provas.config import load_provas
from rag_concursos.provas.importador import importar_prova
from rag_concursos.storage import db
from rag_concursos.texto import normalizar

app = typer.Typer(help="RAG de estudo para concursos de TI.", no_args_is_help=True)

DocOpt = Annotated[Optional[list[int]], typer.Option("--doc", help="Filtra por número do DOC (repetível).")]
SecaoOpt = Annotated[Optional[list[str]], typer.Option("--secao", help="Filtra por seção (repetível).")]


def make_embedder(settings: Settings) -> Embedder:
    return E5Embedder(settings.embedding_model)


def make_llm(settings: Settings) -> LLMClient:
    return build_llm(settings)


def modelo_label(settings: Settings) -> str:
    """Rótulo `provedor:modelo,...` dos provedores configurados, na ordem do fallback."""
    return ",".join(f"{n}:{getattr(settings, f'{n}_model', None)}" for n in settings.llm_providers
                    if getattr(settings, f"{n}_api_key", None) and getattr(settings, f"{n}_model", None))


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


@app.command("importar-provas")
def importar_provas(prova: Annotated[Optional[str], typer.Option("--prova", help="Importa só esta prova (id).")] = None) -> None:
    """Importa as provas reais (provas.yaml) para o banco de questões."""
    _utf8()
    s = Settings()
    if not s.provas_dir.is_dir():
        raise _erro(f"Pasta de provas não encontrada: {s.provas_dir}")
    try:
        configs = load_provas(s.provas_config)
    except (OSError, ValueError) as e:
        raise _erro(f"Configuração de provas inválida: {e}")
    if prova is not None:
        configs = [c for c in configs if c.id == prova]
        if not configs:
            validos = ", ".join(c.id for c in load_provas(s.provas_config))
            raise _erro(f"Prova desconhecida: {prova!r}. Use uma destas: {validos}")
    conn = db.connect(s.db_path)
    falhou = False
    for cfg in configs:
        try:
            questoes, r = importar_prova(cfg, s.provas_dir)
        except (OSError, ValueError, PyPdfError, IndexError, re.error) as e:  # PDF ruim ou marcador sem grupo
            typer.secho(f"{cfg.id}: falhou: {e}", fg=typer.colors.RED)
            falhou = True
            continue
        db.replace_prova_questions(conn, cfg.id, questoes)
        motivos = ", ".join(f"{m} {n}" for m, n in sorted(r.motivos.items(), key=lambda x: (-x[1], x[0])))
        typer.echo(f"{r.id}: {r.total} questões (ok {r.ok}, preliminar {r.preliminar}, "
                   f"anulada {r.anulada}, incompleta {r.incompleta}; motivos: {motivos or '-'})")
    if falhou:
        raise typer.Exit(2)


@app.command()
def classificar(limite: Annotated[Optional[int], typer.Option("--limite", help="Classifica no máximo N questões nesta execução.")] = None) -> None:
    """Classifica as questões de prova no tema (DOC) com o LLM; retoma de onde parou."""
    _utf8()
    s = Settings()
    conn = db.connect(s.db_path)
    try:
        llm = make_llm(s)
    except LLMUnavailable as e:
        raise _erro(str(e))
    try:
        r = classificar_pendentes(conn, llm, modelo_label(s), limite=limite,
                                  progresso=lambda f, t: typer.echo(f"  {f}/{t}"))
    except ValueError as e:
        raise _erro(str(e))
    typer.echo(f"Classificadas: {r.feitas} (Geral: {r.geral}). Pendentes: {r.pendentes}.")
    if r.interrompido:
        typer.secho("Cota do LLM atingida ou provedor indisponível; rode de novo mais tarde para continuar.",
                    fg=typer.colors.RED)
        raise _erro(f"Motivo: {r.motivo}")


@app.command("avaliar")
def avaliar_cmd(limite: Annotated[Optional[int], typer.Option("--limite", help="Avalia no máximo N questões por conjunto.")] = None,
                k: Annotated[Optional[int], typer.Option(help="Quantidade de trechos recuperados (padrão: TOP_K).")] = None,
                saida: Annotated[Path, typer.Option("--saida", help="Arquivo do relatório.")] = Path("docs/avaliacao.md")) -> None:
    """Mede recuperação e acerto com/sem RAG nas provas e no material; retoma de onde parou."""
    _utf8()
    s = Settings()
    conn = db.connect(s.db_path)
    try:
        retriever = build_retriever(conn, s.index_dir, make_embedder(s))
        llm = make_llm(s)
    except (RuntimeError, LLMUnavailable) as e:
        raise _erro(str(e))
    r = avaliar(conn, retriever, llm, modelo_label(s), k=s.top_k if k is None else k, limite=limite,
                progresso=lambda f, t: typer.echo(f"  {f}/{t}"), modelo_embeddings=s.embedding_model)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(render_markdown(r, date.today().isoformat()), encoding="utf-8", newline="\n")
    typer.echo(f"Relatório gravado em {saida}: {r.avaliadas} de {r.total} questões avaliadas.")
    if r.interrompido:
        typer.secho("Cota do LLM atingida ou provedor indisponível; rode de novo mais tarde para continuar.",
                    fg=typer.colors.RED)
        raise _erro(f"Motivo: {r.motivo}")
