"""Linha de comando: rag ingest | buscar | perguntar | importar-provas | classificar | avaliar | simulado | desempenho | servir."""

import random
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
from rag_concursos.estudo.desempenho import calcular
from rag_concursos.estudo.respostas import RespostaInvalida, questoes_em_revisao, registrar_resposta
from rag_concursos.estudo.selecao import Filtros, selecionar
from rag_concursos.llm.client import LLMClient, LLMUnavailable, build_llm
from rag_concursos.index.embedder import E5Embedder, Embedder
from rag_concursos.index.hybrid import build_retriever
from rag_concursos.ingest import ingest_documents
from rag_concursos.material.models import SECOES, format_fonte
from rag_concursos.provas.config import load_provas
from rag_concursos.provas.importador import importar_prova
from rag_concursos.storage import db
from rag_concursos.storage import desempenho_db as ddb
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


ORIGENS = ("prova", "material", "ia")
BANCO_VAZIO = "Banco de questões vazio. Rode `rag ingest` e/ou `rag importar-provas` primeiro."


def _pct(taxa: float | None) -> str:
    return "-" if taxa is None else f"{taxa * 100:.0f}%"


def _cabecalho(q, i: int, n: int, temas: dict[int, tuple[str, str]]) -> str:
    fonte = "/".join(p for p in (q.banca, q.orgao, q.ano) if p)
    tema = "Geral" if q.doc_id is None else temas[q.doc_id][0] if q.doc_id in temas else f"DOC {q.doc_id:02d}"
    partes = [f"Questão {i} de {n}", q.origem] + ([fonte] if fonte else []) + [tema]
    texto = " — ".join(partes[:2]) + " · " + " · ".join(partes[2:])
    return texto + (" · gabarito preliminar" if q.status == "preliminar" else "")


@app.command()
def simulado(
    n: Annotated[int, typer.Option("-n", help="Quantidade de questões.")] = 10,
    doc: DocOpt = None,
    banca: Annotated[Optional[list[str]], typer.Option("--banca", help="Filtra por banca (repetível).")] = None,
    origem: Annotated[Optional[list[str]], typer.Option("--origem", help="prova, material ou ia (repetível).")] = None,
    distribuicao_real: Annotated[bool, typer.Option("--distribuicao-real", help="Segue a proporção de temas das provas reais.")] = False,
    revisao: Annotated[bool, typer.Option("--revisao", help="Só questões da lista de revisão.")] = False,
) -> None:
    """Simulado no terminal: uma questão por vez, com correção e placar."""
    _utf8()
    for o in origem or []:
        if o not in ORIGENS:
            raise _erro(f"Origem desconhecida: {o!r}. Use uma destas: " + ", ".join(ORIGENS))
    s = Settings()
    if not s.db_path.exists():
        raise _erro(BANCO_VAZIO)
    conn = db.connect(s.db_path)
    questoes, temas = db.load_questions(conn), db.load_temas(conn)
    conn.close()
    if not questoes:
        raise _erro(BANCO_VAZIO)
    conn_d = ddb.connect(s.desempenho_db)
    if revisao and not questoes_em_revisao(conn_d, {q.id: q for q in questoes}):
        typer.echo("Sua lista de revisão está vazia.")
        return
    filtros = Filtros(tuple(doc) if doc else None, tuple(banca) if banca else None,
                      tuple(origem) if origem else None, n, distribuicao_real, revisao)
    try:
        escolhidas = selecionar(questoes, filtros, {r.questao_id for r in ddb.listar_respostas(conn_d)},
                                [r.questao_id for r in ddb.revisao_listar(conn_d)], random.Random())
    except ValueError as e:
        raise _erro(str(e))
    sid = ddb.criar_simulado(conn_d, filtros.to_dict(), [q.id for q in escolhidas], ddb.agora_iso())
    if len(escolhidas) < n:
        typer.echo(f"Só há {len(escolhidas)} questões para esses filtros (pedidas: {n}).")
    feitas = acertos = 0
    for i, q in enumerate(escolhidas, start=1):
        typer.echo(f"\n{_cabecalho(q, i, len(escolhidas), temas)}\n{q.enunciado}")
        for letra, texto in q.alternativas.items():
            typer.echo(f"{letra}) {texto}")
        while True:
            try:
                letra = typer.prompt("Sua resposta (letra, ou s para sair)", default="", show_default=False)
            except (typer.Abort, EOFError):
                letra = "s"
            if letra.strip().lower() in ("", "s"):
                typer.echo(f"\nAcertos: {acertos} de {feitas}")
                return
            try:
                res = registrar_resposta(conn_d, q, letra, sid, ddb.agora_iso())
            except RespostaInvalida as e:
                typer.secho(str(e), fg=typer.colors.RED)
                continue
            break
        feitas += 1
        acertos += res.correta
        typer.echo("Correto!" if res.correta else f"Errado. Gabarito: {res.gabarito}")
        if res.comentario:
            typer.echo(res.comentario)
    typer.echo(f"\nAcertos: {acertos} de {feitas}")


@app.command()
def desempenho() -> None:
    """Acerto por tema e banca, foco sugerido e questões em revisão."""
    _utf8()
    s = Settings()
    conn_d = ddb.connect(s.desempenho_db)
    respostas = ddb.listar_respostas(conn_d)
    if not respostas:
        typer.echo("Nenhuma resposta registrada ainda.")
        return
    if not s.db_path.exists():
        raise _erro(BANCO_VAZIO)
    conn = db.connect(s.db_path)
    questoes = {q.id: q for q in db.load_questions(conn)}
    d = calcular(respostas, ddb.listar_simulados(conn_d), questoes, db.load_temas(conn))
    if d.respondidas == 0:
        typer.echo("Nenhuma resposta registrada para as questões atuais do banco.")
        return
    typer.echo(f"Respondidas: {d.respondidas} · Acertos: {d.acertos} ({_pct(d.acertos / d.respondidas)})")
    typer.echo("\nPor tema")
    typer.echo(f"  {'DOC':<5}{'Tema':<32}{'Prior.':<8}{'Resp.':>6}{'Acertos':>9}{'%':>6}")
    for t in d.por_tema:
        doc = "-" if t.doc_id is None else f"{t.doc_id:02d}"
        typer.echo(f"  {doc:<5}{t.tema[:30]:<32}{t.prioridade or '-':<8}{t.respondidas:>6}{t.acertos:>9}{_pct(t.taxa):>6}")
    typer.echo("\nPor banca")
    typer.echo(f"  {'Banca':<37}{'Resp.':>6}{'Acertos':>9}{'%':>6}")
    for b in d.por_banca:
        typer.echo(f"  {b.banca[:35]:<37}{b.respondidas:>6}{b.acertos:>9}{_pct(b.taxa):>6}")
    typer.echo("\nFoco sugerido:")
    for f in d.foco or []:
        typer.echo(f"  DOC {f.doc_id:02d} {f.tema} (prioridade {f.prioridade}): {_pct(f.taxa)} em {f.respondidas} respostas")
    if not d.foco:
        typer.echo("  nenhum")
    typer.echo("\nAinda não praticados:")
    for t in d.nao_praticados:
        typer.echo(f"  DOC {t.doc_id:02d} {t.tema} (prioridade {t.prioridade}): {t.respondidas} respostas")
    if not d.nao_praticados:
        typer.echo("  nenhum")
    typer.echo(f"\nEm revisão: {len(questoes_em_revisao(conn_d, questoes))} questões")


@app.command()
def servir(host: Annotated[str, typer.Option(help="Endereço de escuta.")] = "127.0.0.1",
           port: Annotated[int, typer.Option(help="Porta.")] = 8000) -> None:
    """Sobe a API local (FastAPI) e a interface web."""
    import uvicorn

    from rag_concursos.api.app import create_app

    settings = Settings()
    if (settings.web_dir / "index.html").is_file():
        typer.echo(f"Interface web: http://{host}:{port}/")
    else:
        typer.echo(f"Aviso: interface web não compilada ({settings.web_dir}). "
                   "Rode `cd web && npm install && npm run build`; a API sobe mesmo assim.")
    if settings.modo_publico:
        typer.echo("Modo público: cada visitante usa a própria chave de API e tem o próprio histórico.")
    # No modo público o app fica atrás de um proxy (HTTPS); os cabeçalhos dele trazem o IP real do visitante.
    proxy = {"proxy_headers": True, "forwarded_allow_ips": "*"} if settings.modo_publico else {}
    uvicorn.run(create_app(settings, aquecer=True), host=host, port=port, **proxy)
