"""Aplicação FastAPI: simulados, respostas, desempenho, revisão e perguntas ao material.

Rotas sob `/api` (a raiz fica livre para a SPA). Só `/api/perguntar` chama o LLM.
"""

import logging
from dataclasses import replace
import random
import threading
import weakref
from datetime import datetime, timezone
import time
import hmac
import secrets

import httpx
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager as ContextManager, asynccontextmanager, contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from rag_concursos.storage.db import Conexao
from rag_concursos.answer import answer_question
from rag_concursos.api import schemas
from rag_concursos.config import Settings
from rag_concursos.contribuicoes.envio import LIMITE_ARQUIVO, Envio, EnvioInvalido, montar_envio
from rag_concursos.contribuicoes.github import FalhaGitHub, abrir_pr
from rag_concursos.estudo import apoio
from rag_concursos.estudo.desempenho import _letra, acertou, calcular
from rag_concursos.estudo.respostas import (
    RespostaDuplicada,
    RespostaInvalida,
    ResultadoResposta,
    questoes_em_revisao,
    registrar_resposta,
)
from rag_concursos.estudo.selecao import Filtros, elegivel, selecionar
from rag_concursos.index.embedder import E5Embedder, Embedder
from rag_concursos.index.hybrid import HybridRetriever, build_retriever
from rag_concursos.llm.client import (
    BASE_URLS,
    MODELOS_PADRAO,
    LLMClient,
    LLMError,
    LLMUnavailable,
    build_llm,
    cliente_por_chave,
)
from rag_concursos.material.models import Question, format_fonte
from rag_concursos.storage import db
from rag_concursos.storage import desempenho_db as ddb
from rag_concursos.storage.desempenho_db import SimuladoRow

log = logging.getLogger(__name__)

def _embedder_padrao(settings: Settings) -> Embedder:
    return E5Embedder(settings.embedding_model)


class _Recursos:
    """Embedder, retriever e LLM criados sob demanda, uma vez por app.

    Falha ao montar o retriever (índice ausente) não fica guardada: a próxima requisição tenta de novo.
    """

    def __init__(self, settings: Settings, embedder_factory: Callable[[Settings], Embedder],
                 llm_factory: Callable[[Settings], LLMClient], abrir: Callable[[], ContextManager[Conexao]]):
        self.settings = settings
        self._abrir = abrir
        self._embedder_factory = embedder_factory
        self._llm_factory = llm_factory
        self._lock_retriever = threading.Lock()
        self._lock_llm = threading.Lock()
        self._embedder: Embedder | None = None
        self._retriever: HybridRetriever | None = None
        self._llm: LLMClient | None = None

    def retriever(self) -> HybridRetriever:
        """Levanta `RuntimeError` se o índice não existir."""
        with self._lock_retriever:
            if self._retriever is None:
                if self._embedder is None:
                    self._embedder = self._embedder_factory(self.settings)
                self._retriever = build_retriever(self._abrir, self._embedder)
            return self._retriever

    def retriever_ou_none(self) -> HybridRetriever | None:
        try:
            return self.retriever()
        except RuntimeError:
            return None

    def aquecer(self) -> None:
        """Carrega embedder e retriever em segundo plano; a 1ª resposta não espera o modelo (~70 s).

        `_lock_retriever` impede carga dupla se uma requisição chegar antes. Falha só vai para o log.
        """
        def _carregar() -> None:
            try:
                self.retriever_ou_none()
            except Exception as e:
                log.warning("Aquecimento do índice falhou: %s: %s", type(e).__name__, e)
            try:  # o modelo (torch) só carrega no primeiro embed: a parte mais lenta de uma função fria
                with self._lock_retriever:
                    if self._embedder is None:
                        self._embedder = self._embedder_factory(self.settings)
                    embedder = self._embedder
                embedder.embed_query("aquecimento")
            except Exception as e:
                log.warning("Aquecimento do embedder falhou: %s: %s", type(e).__name__, e)

        threading.Thread(target=_carregar, name="aquecer-embedder", daemon=True).start()

    def llm(self) -> LLMClient:
        """Levanta `LLMUnavailable` se nenhum provedor estiver configurado."""
        with self._lock_llm:
            if self._llm is None:
                self._llm = self._llm_factory(self.settings)
            return self._llm


@contextmanager
def _bancos(abrir: Callable[[], ContextManager[Conexao]], publico: bool) -> Iterator[tuple[Conexao, Conexao]]:
    """Conexão desta requisição, devolvida como (material, estudo): os dois schemas estão no mesmo banco.

    No modo público tudo roda numa transação que sempre termina em ROLLBACK: o simulado é montado e corrigido, mas
    nada fica gravado (o site público não guarda histórico de ninguém).
    """
    with abrir() as conn:
        if publico:
            with conn.transaction(force_rollback=True):
                yield conn, conn
        else:
            yield conn, conn


_SEM_HISTORICO = "O site público não guarda histórico: desempenho e revisão ficam só no uso local."


ENVIOS_SIMULTANEOS = 3  # PRs sendo abertos ao mesmo tempo; o resto recebe 503 em vez de prender o servidor
ENVIOS_POR_HORA_NO_TOTAL = 30  # teto do site inteiro, além dos 3 por IP
_FOLGA_MULTIPART = 1024 * 1024  # campos de texto e cabeçalhos do multipart, além do arquivo


class _CorpoGrande(Exception):
    pass


class _PortaoDeEnvio:
    """Roda antes de o FastAPI ler o corpo de POST /api/contribuicoes: desligado, limite por IP e tamanho.

    Sem isso o multipart inteiro (de qualquer tamanho) seria gravado em disco antes da rota decidir alguma coisa.
    """

    def __init__(self, app, caminho: str, maximo: int, antes: Callable[[Request], JSONResponse | None]):
        self.app, self.caminho, self.maximo, self.antes = app, caminho, maximo, antes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != self.caminho or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        grande = JSONResponse({"detail": "O envio passou de 4 MB."}, status_code=413)
        recusa = self.antes(Request(scope))
        tamanho = dict(scope["headers"]).get(b"content-length", b"")
        if recusa is None and tamanho.isdigit() and int(tamanho) > self.maximo:
            recusa = grande
        if recusa is not None:
            await recusa(scope, receive, send)
            return

        recebidos, estourou = 0, False

        async def receber():
            nonlocal recebidos, estourou
            msg = await receive()
            if msg["type"] == "http.request":
                recebidos += len(msg.get("body", b""))
                if recebidos > self.maximo:
                    estourou = True
                    raise _CorpoGrande
            return msg

        async def enviar(msg):
            if not estourou:  # a resposta de erro do FastAPI dá lugar ao 413
                await send(msg)

        try:
            await self.app(scope, receber, enviar)
        except _CorpoGrande:
            pass
        if estourou:
            await grande(scope, receive, send)


class _ExigeSegredo:
    """Recusa (403) toda requisição sem o cabeçalho X-Segredo-Origem certo: só o Worker da frente o conhece.

    Sem isso, quem chamasse a URL do Lambda direto poderia escrever o X-Forwarded-For que quisesse e escapar do limite
    por IP. A comparação é em tempo constante e o segredo nunca volta na resposta.
    """

    def __init__(self, app, segredo: str):
        self.app, self.segredo = app, segredo.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            recebido = dict(scope["headers"]).get(b"x-segredo-origem", b"")
            if not hmac.compare_digest(recebido, self.segredo):
                await JSONResponse({"detail": "Acesso direto não permitido."}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


class _Limite:
    """Janela deslizante por chave (IP): no máximo `por_minuto` pedidos a cada `janela_s` segundos. 0 desliga."""

    _MAX_CHAVES = 10_000  # acima disso, varre as chaves sem pedidos recentes

    def __init__(self, por_minuto: int, janela_s: float = 60):
        self.por_minuto = por_minuto
        self.janela_s = janela_s
        self._lock = threading.Lock()
        self._vezes: dict[str, deque[float]] = {}

    def permitir(self, chave: str) -> bool:
        if self.por_minuto <= 0:
            return True
        agora = time.monotonic()
        with self._lock:
            if len(self._vezes) > self._MAX_CHAVES:
                self._vezes = {k: f for k, f in self._vezes.items() if f and agora - f[-1] < self.janela_s}
            fila = self._vezes.setdefault(chave, deque())
            while fila and agora - fila[0] >= self.janela_s:
                fila.popleft()
            if len(fila) >= self.por_minuto:
                return False
            fila.append(agora)
            return True


def _ip(request: Request, settings: Settings) -> str:
    """IP do cliente. No modo público, o que o proxy confiável acrescentou ao `X-Forwarded-For`.

    O cliente pode escrever o que quiser à esquerda do cabeçalho; cada proxy acrescenta à direita o endereço de quem
    o chamou. Com `PROXIES_CONFIAVEIS` = n, vale o n-ésimo valor a partir da direita.
    """
    direto = request.client.host if request.client else "?"
    if not settings.modo_publico:
        return direto
    valores = [v.strip() for v in request.headers.get("x-forwarded-for", "").split(",") if v.strip()]
    n = settings.proxies_confiaveis
    return valores[-n] if n > 0 and len(valores) >= n else direto


_COTA_DO_SITE = ("A cota gratuita de perguntas do site acabou por enquanto. Para continuar, adicione a sua chave de "
                 "API pessoal (gratuita) em Configurações.")


def _sem_chave(texto: str, chave: str | None) -> str:
    """Tira a chave do visitante de qualquer mensagem que volte para o navegador."""
    return texto.replace(chave, "***") if chave else texto


def _nome_tema(doc_id: int | None, temas: dict[int, tuple[str, str]]) -> str:
    if doc_id is None:
        return "Geral"
    return temas[doc_id][0] if doc_id in temas else f"DOC {doc_id:02d}"


def _publica(q: Question, temas: dict[int, tuple[str, str]]) -> dict:
    return {"id": q.id, "origem": q.origem, "status": q.status, "banca": q.banca, "orgao": q.orgao,
            "ano": q.ano, "doc_id": q.doc_id, "tema": _nome_tema(q.doc_id, temas),
            "enunciado": q.enunciado, "alternativas": q.alternativas}


def _resultado(r: ResultadoResposta, trechos: list[dict]) -> dict:
    return {"questao_id": r.questao_id, "alternativa": r.alternativa, "correta": r.correta,
            "gabarito": r.gabarito, "comentario": r.comentario, "status": r.status,
            "em_revisao": r.em_revisao, "acertos_seguidos": r.acertos_seguidos, "trechos": trechos}


def _linha(obj, *campos: str) -> dict:
    """Campos da linha + `taxa` (propriedade das linhas de tema, banca e simulado; `asdict` não a inclui)."""
    return {**{c: getattr(obj, c) for c in campos}, "taxa": obj.taxa}


def _detail_de_validacao(exc: RequestValidationError) -> str:
    """Erros do pydantic em texto: `campo: mensagem; ...` (caminho sem o `body` inicial)."""
    partes = []
    for erro in exc.errors():
        loc = [str(p) for p in erro.get("loc", ())]
        if loc and loc[0] == "body":
            loc = loc[1:]
        campo = ".".join(loc)
        partes.append(f"{campo}: {erro.get('msg', '')}" if campo else str(erro.get("msg", "")))
    return "; ".join(partes) or "Requisição inválida."


def _simulado(sim: SimuladoRow, conn: Conexao, dconn: Conexao) -> dict:
    """Monta o `Simulado`; respostas antigas vêm com o estado atual da revisão e sem trechos.

    Questão que ainda existe fica listada qualquer que seja o status atual; a resposta usa o
    gabarito/comentário atuais (podem ser `None` se ela virou incompleta ou anulada).
    """
    questoes = {q.id: q for q in db.load_questions(conn)}
    temas = db.load_temas(conn)
    respostas = {r.questao_id: r for r in ddb.listar_respostas(dconn, sim.id)}
    revisao = {r.questao_id: r.acertos_seguidos for r in ddb.revisao_listar(dconn)}

    itens, indisponiveis = [], []
    for ordem, qid in enumerate(sim.questao_ids, start=1):
        q = questoes.get(qid)
        if q is None:
            indisponiveis.append(qid)
            continue
        resposta = None
        if qid in respostas:
            r = respostas[qid]
            resultado = ResultadoResposta(qid, r.alternativa, acertou(r, q), q.gabarito, q.comentario,
                                          q.status, qid in revisao, revisao.get(qid, 0))
            resposta = _resultado(resultado, [])
        itens.append({**_publica(q, temas), "ordem": ordem, "resposta": resposta})
    return {"id": sim.id, "criado_em": sim.criado_em, "filtros": sim.filtros,
            "solicitadas": sim.filtros.get("quantidade", len(sim.questao_ids)),
            "questoes": itens, "indisponiveis": indisponiveis}


def _ou_none(valores: list | None) -> tuple | None:
    return tuple(valores) if valores else None


_pools: "weakref.WeakSet[ConnectionPool]" = weakref.WeakSet()


def _abrir_pool(settings: Settings) -> ConnectionPool:
    """Pool de conexões do app. `check` testa a conexão antes de emprestar: o Neon gratuito derruba conexões paradas.

    `prepare_threshold=None` desliga prepared statements (seguro também atrás de pgbouncer). Abre sem esperar o
    banco: se ele estiver fora do ar, as rotas falham e se recuperam sozinhas quando ele voltar.
    """
    db.validar_url(settings.url_do_banco)  # URL malformada: o pool registraria o erro do psycopg, que traz a senha
    pool = ConnectionPool(
        settings.url_do_banco, min_size=1, max_size=10, open=True, name="rag", timeout=15,
        kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": None},
        configure=db.configurar, check=ConnectionPool.check_connection,
    )
    _pools.add(pool)
    return pool


def fechar_pools() -> None:
    """Fecha os pools ainda abertos (testes que não passam pelo ciclo de vida do app)."""
    for pool in list(_pools):
        pool.close(timeout=1)


def create_app(settings: Settings, embedder_factory: Callable[[Settings], Embedder] | None = None,
               llm_factory: Callable[[Settings], LLMClient] | None = None, aquecer: bool = False,
               llm_por_chave: Callable[[str, str, str], LLMClient] = cliente_por_chave,
               publicar_contribuicao: Callable[[Envio], int] | None = None) -> FastAPI:
    """`aquecer=True` (usado por `rag servir`) começa a carregar o embedder numa thread já na criação."""
    pool = _abrir_pool(settings)
    recursos = _Recursos(settings, embedder_factory or _embedder_padrao, llm_factory or build_llm, pool.connection)
    if aquecer:
        recursos.aquecer()
    if not settings.modo_publico:  # no site público o usuário do banco não pode criar tabelas
        try:
            with pool.connection() as conn:
                db.preparar(conn)
        except (db.BancoIndisponivel, PoolTimeout):
            log.warning("Postgres indisponível em %s. As rotas que usam o banco vão falhar até ele voltar.",
                        db.onde(settings.url_do_banco))

    @asynccontextmanager
    async def ciclo_de_vida(_app: FastAPI):
        yield
        pool.close()

    app = FastAPI(title="RAG Concursos — estudo", lifespan=ciclo_de_vida)
    app.state.recursos = recursos

    @app.exception_handler(PoolTimeout)
    @app.exception_handler(psycopg.OperationalError)
    async def banco_indisponivel(_request: Request, _exc: Exception) -> JSONResponse:
        log.warning("Postgres indisponível em %s.", db.onde(settings.url_do_banco))  # nunca o erro: pode ter a senha
        return JSONResponse(status_code=503, content={
            "detail": "Banco de dados indisponível no momento. Tente de novo em instantes."})

    @app.exception_handler(RequestValidationError)
    async def erro_de_validacao(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": _detail_de_validacao(exc)})

    @app.get("/api/filtros", response_model=schemas.Filtros)
    def filtros() -> dict:
        with pool.connection() as conn:
            elegiveis = [q for q in db.load_questions(conn) if elegivel(q)]
            temas = db.load_temas(conn)
        contagem: dict[int | None, int] = {}
        for q in elegiveis:
            contagem[q.doc_id] = contagem.get(q.doc_id, 0) + 1
        return {
            "temas": [{"doc_id": d, "tema": nome, "prioridade": _letra(prioridade),
                       "questoes": contagem.get(d, 0)}
                      for d, (nome, prioridade) in temas.items()],
            "bancas": sorted({q.banca for q in elegiveis if q.banca}),
            "origens": sorted({q.origem for q in elegiveis}),
            "sem_tema": contagem.get(None, 0),
        }

    @app.post("/api/simulados", status_code=201, response_model=schemas.Simulado)
    def criar_simulado(request: Request, corpo: schemas.NovoSimulado) -> dict:
        if not limite_escritas.permitir(_ip(request, settings)):
            raise HTTPException(429, "Muitas ações em pouco tempo. Espere um minuto e tente de novo.")
        if settings.modo_publico and corpo.somente_revisao:
            raise HTTPException(422, _SEM_HISTORICO)
        f = Filtros(doc_ids=_ou_none(corpo.doc_ids), bancas=_ou_none(corpo.bancas),
                    origens=_ou_none(corpo.origens), quantidade=corpo.quantidade,
                    distribuicao_real=corpo.distribuicao_real, somente_revisao=corpo.somente_revisao)
        with _bancos(pool.connection, settings.modo_publico) as (conn, dconn):
            questoes = db.load_questions(conn)
            respondidas = {r.questao_id for r in ddb.listar_respostas(dconn)}
            em_revisao = [r.questao_id for r in ddb.revisao_listar(dconn)]
            try:
                escolhidas = selecionar(questoes, f, respondidas, em_revisao, random.Random())
            except ValueError as e:
                raise HTTPException(422, str(e)) from e
            sid = ddb.criar_simulado(dconn, f.to_dict(), [q.id for q in escolhidas], ddb.agora_iso())
            sim = _simulado(ddb.carregar_simulado(dconn, sid), conn, dconn)
        if settings.modo_publico:  # nada foi gravado; o navegador guarda o simulado enquanto a aba estiver aberta
            sim["id"] = secrets.randbelow(2**31 - 1) + 1
        return sim

    @app.get("/api/simulados/{simulado_id}", response_model=schemas.Simulado)
    def ver_simulado(simulado_id: int) -> dict:
        if settings.modo_publico:
            raise HTTPException(404, "Simulado não encontrado: no site público ele fica só na aba em que foi criado.")
        with _bancos(pool.connection, settings.modo_publico) as (conn, dconn):
            sim = ddb.carregar_simulado(dconn, simulado_id)
            if sim is None:
                raise HTTPException(404, "Simulado não encontrado.")
            return _simulado(sim, conn, dconn)

    @app.post("/api/respostas", response_model=schemas.Resultado)
    def responder(request: Request, corpo: schemas.NovaResposta) -> dict:
        if not limite_escritas.permitir(_ip(request, settings)):
            raise HTTPException(429, "Muitas ações em pouco tempo. Espere um minuto e tente de novo.")
        with _bancos(pool.connection, settings.modo_publico) as (conn, dconn):
            q = next((x for x in db.load_questions(conn) if x.id == corpo.questao_id), None)
            if q is None:
                raise HTTPException(404, "Questão não encontrada.")
            simulado_id = None if settings.modo_publico else corpo.simulado_id  # público: só corrige, não grava
            if simulado_id is not None and ddb.carregar_simulado(dconn, simulado_id) is None:
                raise HTTPException(404, "Simulado não encontrado.")
            try:
                r = registrar_resposta(dconn, q, corpo.alternativa, simulado_id, ddb.agora_iso())
                if settings.modo_publico:
                    r = replace(r, em_revisao=False, acertos_seguidos=0)
            except RespostaDuplicada as e:
                raise HTTPException(409, str(e)) from e
            except RespostaInvalida as e:
                raise HTTPException(422, str(e)) from e
        try:  # trechos são opcionais: a resposta já foi gravada e precisa voltar mesmo se a busca falhar
            hits = apoio.trechos_de_apoio(q, recursos.retriever_ou_none())
            trechos = [{"fonte": format_fonte(h.chunk.doc_id, h.chunk.secao, h.chunk.pagina_inicial,
                                              h.chunk.pagina_final), "texto": h.chunk.texto} for h in hits]
        except Exception as e:
            log.warning("Busca de trechos de apoio falhou: %s: %s", type(e).__name__, e)
            trechos = []
        return _resultado(r, trechos)

    @app.get("/api/desempenho", response_model=schemas.Desempenho)
    def desempenho() -> dict:
        if settings.modo_publico:
            raise HTTPException(404, _SEM_HISTORICO)
        with _bancos(pool.connection, settings.modo_publico) as (conn, dconn):
            d = calcular(ddb.listar_respostas(dconn), ddb.listar_simulados(dconn),
                         {q.id: q for q in db.load_questions(conn)}, db.load_temas(conn))
        tema = ("doc_id", "tema", "prioridade", "respondidas", "acertos")
        return {
            "respondidas": d.respondidas,
            "acertos": d.acertos,
            "por_tema": [_linha(t, *tema) for t in d.por_tema],
            "por_banca": [_linha(b, "banca", "respondidas", "acertos") for b in d.por_banca],
            "historico": [_linha(s, "id", "criado_em", "total", "respondidas", "acertos")
                          for s in d.historico],
            "foco": [vars(i) for i in d.foco],
            "nao_praticados": [_linha(t, *tema) for t in d.nao_praticados],
        }

    @app.get("/api/revisao", response_model=schemas.Revisao)
    def revisao() -> dict:
        if settings.modo_publico:
            raise HTTPException(404, _SEM_HISTORICO)
        with _bancos(pool.connection, settings.modo_publico) as (conn, dconn):
            temas = db.load_temas(conn)
            fila = questoes_em_revisao(dconn, {q.id: q for q in db.load_questions(conn)})
        return {"questoes": [{**_publica(q, temas), "acertos_seguidos": row.acertos_seguidos,
                              "ultima_tentativa": row.ultima_tentativa} for q, row in fila]}

    limite = _Limite(settings.limite_perguntas_por_minuto)
    # Teto global da chave do dono: trocar de IP (ou falsificá-lo) não aumenta o total.
    limite_site = _Limite(settings.limite_chave_do_site_por_hora, janela_s=3600)
    limite_envios = _Limite(3, janela_s=3600)
    limite_envios_total = _Limite(ENVIOS_POR_HORA_NO_TOTAL, janela_s=3600)
    publicando = threading.BoundedSemaphore(ENVIOS_SIMULTANEOS)
    aceita_contribuicoes = bool(settings.contribuicoes_repo and settings.contribuicoes_token)
    # Só https: o link vira um <a href> na página e não pode ser javascript: nem http.
    formulario = (settings.contribuicoes_formulario_url or "").strip()
    formulario_contribuicao = formulario if formulario.startswith("https://") and len(formulario) > 8 else None

    def _portao(request: Request) -> JSONResponse | None:
        if not aceita_contribuicoes:
            return JSONResponse({"detail": "O envio de material não está disponível neste site."}, status_code=404)
        if not limite_envios.permitir(_ip(request, settings)) or not limite_envios_total.permitir("site"):
            return JSONResponse({"detail": "Limite de envios por hora atingido. Tente de novo mais tarde."},
                                status_code=429)
        return None

    app.add_middleware(_PortaoDeEnvio, caminho="/api/contribuicoes", maximo=LIMITE_ARQUIVO + _FOLGA_MULTIPART,
                       antes=_portao)

    def _publicar_no_github(envio: Envio) -> int:
        with httpx.Client(timeout=httpx.Timeout(10, connect=5)) as http:
            return abrir_pr(envio, settings.contribuicoes_repo or "", settings.contribuicoes_token or "", http)

    publicar = publicar_contribuicao or _publicar_no_github

    @app.post("/api/contribuicoes", status_code=201, response_model=schemas.Recebido)
    def contribuir(request: Request, titulo: str = Form(""), autor_ou_fonte: str = Form(""), link: str = Form(""),
                   licenca: str = Form(""), observacao: str = Form(""), enviado_por: str = Form(""),
                   declaracao_direitos: bool = Form(False), texto: str | None = Form(None),
                   arquivo: UploadFile | None = File(None)) -> dict:
        """Valida o envio e abre um PR no repositório privado; nada fica guardado no servidor."""
        # desligado, limite por IP e tamanho do corpo já foram checados em _PortaoDeEnvio
        # o teto de envios simultâneos cobre também a leitura do PDF, que é a parte pesada
        if not publicando.acquire(blocking=False):
            raise HTTPException(503, "Muitos envios agora. Tente de novo em alguns minutos.")
        try:
            return _contribuir(titulo, autor_ou_fonte, link, licenca, observacao, enviado_por, declaracao_direitos,
                               texto, arquivo)
        finally:
            publicando.release()

    def _contribuir(titulo, autor_ou_fonte, link, licenca, observacao, enviado_por, declaracao_direitos, texto,
                    arquivo) -> dict:
        dados = arquivo.file.read(LIMITE_ARQUIVO + 1) if arquivo is not None else None
        try:
            envio = montar_envio(titulo=titulo, autor_ou_fonte=autor_ou_fonte, link=link, licenca=licenca,
                                 observacao=observacao, enviado_por=enviado_por,
                                 declaracao_direitos=declaracao_direitos, texto=texto,
                                 nome_arquivo=arquivo.filename if arquivo is not None else None, arquivo=dados,
                                 agora=datetime.now(timezone.utc))
        except EnvioInvalido as e:
            raise HTTPException(422, str(e)) from None
        try:
            publicar(envio)
        except FalhaGitHub as e:
            log.warning("Envio de contribuição falhou: %s", _sem_chave(str(e), settings.contribuicoes_token))
            raise HTTPException(502, "Não foi possível registrar o envio agora. Tente de novo mais tarde.") from None
        return {"recebido": True}
    limite_escritas = _Limite(settings.limite_escritas_por_minuto)

    def _modelos_padrao() -> dict[str, str | None]:
        return {"groq": settings.groq_model or MODELOS_PADRAO["groq"],
                "gemini": settings.gemini_model or MODELOS_PADRAO["gemini"]}

    # No site público, a chave do .env (do dono) só atende quem não trouxe a própria; a cota é dividida por todos.
    chave_do_site = settings.modo_publico and any(
        nome in BASE_URLS and getattr(settings, f"{nome}_api_key", None) and getattr(settings, f"{nome}_model", None)
        for nome in settings.llm_providers)

    @app.get("/api/config", response_model=schemas.Config)
    def config() -> dict:
        return {"modo_publico": settings.modo_publico, "aceita_contribuicoes": aceita_contribuicoes,
                "provedores": [{"nome": n, "modelo_padrao": m} for n, m in _modelos_padrao().items()],
                "chave_do_site": chave_do_site, "formulario_contribuicao": formulario_contribuicao}

    def _llm_da_requisicao(provedor: str | None, chave: str | None, modelo: str | None) -> LLMClient:
        if not chave:
            if settings.modo_publico and not chave_do_site:
                raise HTTPException(401, "Adicione a sua chave de API em Configurações para usar o chat.")
            return recursos.llm()
        provedor = (provedor or "groq").strip().lower()
        if provedor not in BASE_URLS:
            raise HTTPException(422, f"Provedor desconhecido: use {' ou '.join(BASE_URLS)}.")
        modelo = (modelo or "").strip() or _modelos_padrao()[provedor]
        if not modelo:
            raise HTTPException(422, "Informe o modelo do provedor em Configurações.")
        return llm_por_chave(provedor, chave.strip(), modelo)

    @app.post("/api/perguntar", response_model=schemas.RespostaPergunta)
    def perguntar(request: Request, corpo: schemas.NovaPergunta,
                  x_llm_provedor: str | None = Header(None), x_llm_chave: str | None = Header(None),
                  x_llm_modelo: str | None = Header(None)) -> dict:
        if not limite.permitir(_ip(request, settings)):
            raise HTTPException(429, "Muitas perguntas em pouco tempo. Espere um minuto e tente de novo.")
        try:
            retriever = recursos.retriever()
        except RuntimeError as e:
            raise HTTPException(503, str(e)) from e
        if settings.modo_publico and not x_llm_chave and chave_do_site and not limite_site.permitir("site"):
            raise HTTPException(503, _COTA_DO_SITE)
        try:
            llm = _llm_da_requisicao(x_llm_provedor, x_llm_chave, x_llm_modelo)
            # `pool.connection` (e não uma conexão aberta): o cache pega conexões curtas e solta antes da busca e do
            # LLM. Segurar uma durante a chamada ao LLM esgotaria o pool com poucas perguntas simultâneas.
            resposta = answer_question(corpo.pergunta, retriever, llm, pool.connection, k=settings.top_k,
                                       usar_cache=not settings.modo_publico,
                                       doc_ids=corpo.doc_ids or None, secoes=corpo.secoes or None)
        except (LLMUnavailable, LLMError) as e:
            if settings.modo_publico and not x_llm_chave:
                # A chave do site falhou (em geral, cota esgotada). O erro do provedor fica só no log do servidor.
                log.warning("Chave do site falhou: %s", type(e).__name__)
                raise HTTPException(503, _COTA_DO_SITE) from None
            if isinstance(e, LLMUnavailable):
                raise HTTPException(503, _sem_chave(str(e), x_llm_chave)) from None
            texto = str(e)
            if x_llm_chave and ("AuthenticationError" in texto or "PermissionDeniedError" in texto):
                raise HTTPException(502, "O provedor recusou a sua chave de API. Confira a chave e o provedor "
                                         "em Configurações.") from None
            raise HTTPException(502, _sem_chave(texto, x_llm_chave)) from None
        return {"texto": resposta.texto, "recusou": resposta.recusou, "sem_citacao": resposta.sem_citacao,
                "citacoes": [{"n": c.n, "fonte": c.label(), "doc_id": c.doc_id, "tema": c.tema}
                             for c in resposta.citacoes]}

    if settings.modo_publico and settings.segredo_origem:
        # Por último: é o primeiro a rodar.
        app.add_middleware(_ExigeSegredo, segredo=settings.segredo_origem.get_secret_value())
    _servir_spa(app, settings.web_dir)
    return app


class _Estaticos(StaticFiles):
    """`StaticFiles` que, sem a pasta (interface não compilada), responde 404 em vez de 500."""

    async def check_config(self) -> None:
        if self.directory is not None and Path(self.directory).is_dir():
            await super().check_config()


def _servir_spa(app: FastAPI, web_dir: Path) -> None:
    """`/assets` estático e fallback de SPA; registrado depois das rotas da API para não encobri-las.

    `/api/...` inexistente continua 404 JSON (não vira `index.html`). Sem build, a raiz responde 503.
    """
    app.mount("/assets", _Estaticos(directory=web_dir / "assets", check_dir=False), name="assets")

    def _api_inexistente() -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": "Rota não encontrada."})

    # Qualquer método: sem isto um POST em `/api/x` casaria só o caminho do fallback (GET) e daria 405.
    @app.api_route("/api/{_resto:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   include_in_schema=False)
    def api_inexistente(_resto: str) -> JSONResponse:
        return _api_inexistente()

    @app.get("/{caminho:path}", include_in_schema=False)
    def spa(caminho: str):
        if caminho == "api" or caminho.startswith("api/"):
            return _api_inexistente()
        index = web_dir / "index.html"
        if index.is_file():
            return FileResponse(index)
        return PlainTextResponse(
            "Interface web não compilada. Rode `npm install` e `npm run build` em web/.", status_code=503)
