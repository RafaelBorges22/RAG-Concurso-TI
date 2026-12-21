"""Persistência no Postgres: material (documentos, trechos, questões, caches) e histórico de estudo.

Textos que são ordenados (ids, datas ISO) usam `COLLATE "C"`: mesma ordem byte a byte do SQLite, sem depender do
idioma do servidor. Um banco, dois schemas: `material` e `estudo`. A conexão usa `search_path = material, estudo` (os nomes de tabela não
colidem), então as consultas usam nomes curtos. `autocommit` ligado: quem precisa agrupar escritas usa
`with conn.transaction():` (no psycopg, `with conn:` FECHA a conexão).
"""

import numpy as np
import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from rag_concursos.material.models import ID_CONTRIBUICAO_MIN, Chunk, DocMeta, Question

Conexao = psycopg.Connection

_SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA IF NOT EXISTS material;
CREATE SCHEMA IF NOT EXISTS estudo;
CREATE TABLE IF NOT EXISTS material.documentos (
    doc_id BIGINT PRIMARY KEY,
    tema TEXT NOT NULL,
    prioridade TEXT NOT NULL,
    questoes_levantamento INTEGER,
    arquivo TEXT NOT NULL,
    hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS material.trechos (
    id TEXT COLLATE "C" PRIMARY KEY,
    doc_id BIGINT NOT NULL,
    tema TEXT NOT NULL,
    prioridade TEXT NOT NULL,
    secao TEXT NOT NULL,
    pagina_inicial INTEGER NOT NULL,
    pagina_final INTEGER NOT NULL,
    texto TEXT NOT NULL,
    embedding vector  -- sem dimensão fixa: a busca é exata (sem índice aproximado), e o modelo define a dimensão
);
CREATE INDEX IF NOT EXISTS idx_trechos_doc ON material.trechos(doc_id);
CREATE TABLE IF NOT EXISTS material.questoes (
    id TEXT COLLATE "C" PRIMARY KEY,
    origem TEXT NOT NULL,
    doc_id BIGINT,
    banca TEXT,
    orgao TEXT,
    ano TEXT,
    enunciado TEXT NOT NULL,
    alternativas JSONB NOT NULL,
    gabarito TEXT,
    comentario TEXT,
    status TEXT NOT NULL,
    trechos_fonte JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS material.cache_respostas (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS material.classificacoes (
    questao_id TEXT COLLATE "C" PRIMARY KEY,
    doc_id BIGINT,
    confianca TEXT NOT NULL,
    modelo TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS material.indice (
    unica BOOLEAN PRIMARY KEY DEFAULT true CHECK (unica),
    modelo TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS material.lote_cache (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS estudo.simulados (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    criado_em TEXT NOT NULL,
    filtros JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS estudo.simulado_questoes (
    simulado_id BIGINT NOT NULL REFERENCES estudo.simulados(id),
    ordem INTEGER NOT NULL,
    questao_id TEXT COLLATE "C" NOT NULL,
    PRIMARY KEY (simulado_id, ordem)
);
CREATE TABLE IF NOT EXISTS estudo.respostas (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    simulado_id BIGINT REFERENCES estudo.simulados(id),
    questao_id TEXT COLLATE "C" NOT NULL,
    alternativa TEXT NOT NULL,
    correta BOOLEAN NOT NULL,
    respondido_em TEXT NOT NULL,
    UNIQUE (simulado_id, questao_id)
);
CREATE TABLE IF NOT EXISTS estudo.revisao (
    questao_id TEXT COLLATE "C" PRIMARY KEY,
    acertos_seguidos INTEGER NOT NULL,
    ultima_tentativa TEXT COLLATE "C" NOT NULL
);
"""


class BancoIndisponivel(Exception):
    """Não deu para conectar. A mensagem tem host e porta, nunca a senha."""


def onde(url: str) -> str:
    """`host:porta` da URL, para mensagens (nunca a senha)."""
    try:
        info = psycopg.conninfo.conninfo_to_dict(url)
    except psycopg.ProgrammingError:
        return "endereço inválido"
    return f"{info.get('host') or 'localhost'}:{info.get('port') or 5432}"


def configurar(conn: Conexao) -> None:
    """O que toda conexão precisa: schemas no caminho de busca e o tipo `vector` (o pool da API chama isto também)."""
    conn.execute("SET search_path TO material, estudo, public")
    try:
        register_vector(conn)
    except psycopg.ProgrammingError:
        pass  # banco novo, extensão ainda não criada: `preparar` registra depois de criá-la


_URL_INVALIDA = ("DATABASE_URL inválida. Confira o formato (postgresql://usuario:senha@host:porta/banco) e os "
                 "caracteres especiais da senha: codifique-os como %XX (por exemplo, @ vira %40 e % vira %25).")


def validar_url(url: str) -> None:
    """Recusa URL malformada antes de usá-la: o erro do psycopg repetiria o trecho com a senha."""
    try:
        psycopg.conninfo.conninfo_to_dict(url)
    except psycopg.ProgrammingError:
        raise BancoIndisponivel(_URL_INVALIDA) from None


def conectar(url: str) -> Conexao:
    """Conexão com `autocommit`, linhas como `dict` e o `search_path` dos dois schemas."""
    validar_url(url)
    try:
        conn = psycopg.connect(url, autocommit=True, row_factory=dict_row)
    except psycopg.OperationalError:
        raise BancoIndisponivel(f"Não foi possível conectar ao Postgres em {onde(url)}.") from None
    except psycopg.ProgrammingError:
        raise BancoIndisponivel(_URL_INVALIDA) from None
    configurar(conn)
    return conn


def preparar(conn: Conexao) -> None:
    """Cria extensão, schemas e tabelas que faltarem. Precisa de um usuário com permissão de criar."""
    with conn.transaction():
        conn.execute(_SCHEMA)
    register_vector(conn)


def get_doc_hashes(conn: Conexao) -> dict[int, str]:
    return {r["doc_id"]: r["hash"] for r in conn.execute("SELECT doc_id, hash FROM documentos")}


def _delete(conn: Conexao, doc_id: int) -> list[str]:
    old = [r["id"] for r in conn.execute("SELECT id FROM trechos WHERE doc_id = %s", (doc_id,))]
    conn.execute("DELETE FROM trechos WHERE doc_id = %s", (doc_id,))
    conn.execute("DELETE FROM questoes WHERE doc_id = %s AND origem = 'material'", (doc_id,))
    conn.execute("DELETE FROM documentos WHERE doc_id = %s", (doc_id,))
    return old


_INSERIR_QUESTAO = "INSERT INTO questoes VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"


def _linha_questao(q: Question) -> tuple:
    return (q.id, q.origem, q.doc_id, q.banca, q.orgao, q.ano, q.enunciado,
            Jsonb(q.alternativas), q.gabarito, q.comentario, q.status, Jsonb(q.trechos_fonte))


def replace_document(conn: Conexao, meta: DocMeta, file_hash: str, chunks: list[Chunk],
                     questions: list[Question], vetores: np.ndarray | None = None) -> list[str]:
    """Troca o documento numa transação; `vetores[i]` é o embedding de `chunks[i]` (None = sem vetores)."""
    with conn.transaction(), conn.cursor() as cur:
        old = _delete(conn, meta.doc_id)
        cur.execute(
            "INSERT INTO documentos VALUES (%s, %s, %s, %s, %s, %s)",
            (meta.doc_id, meta.tema, meta.prioridade, meta.questoes_levantamento, meta.arquivo, file_hash),
        )
        vs = [None] * len(chunks) if vetores is None else [np.asarray(v, dtype=np.float32) for v in vetores]
        cur.executemany(
            "INSERT INTO trechos (id, doc_id, tema, prioridade, secao, pagina_inicial, pagina_final, texto, embedding)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [(c.id, c.doc_id, c.tema, c.prioridade, c.secao, c.pagina_inicial, c.pagina_final, c.texto, v)
             for c, v in zip(chunks, vs)],
        )
        cur.executemany(_INSERIR_QUESTAO, [_linha_questao(q) for q in questions])
    return old


def replace_prova_questions(conn: Conexao, prova_id: str, questoes: list[Question]) -> None:
    """Troca, numa transação, as questões de uma prova (ids `prv-{prova_id}-<número>`)."""
    prefixo = f"prv-{prova_id}-"
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(
            "DELETE FROM questoes WHERE origem = 'prova' AND substr(id, 1, %s) = %s AND substr(id, %s) ~ '^[0-9]*$'",
            (len(prefixo), prefixo, len(prefixo) + 1),
        )
        cur.executemany(_INSERIR_QUESTAO, [_linha_questao(q) for q in questoes])


def delete_document(conn: Conexao, doc_id: int) -> list[str]:
    with conn.transaction():
        return _delete(conn, doc_id)


def load_chunks(conn: Conexao) -> dict[str, Chunk]:
    rows = conn.execute("SELECT id, doc_id, tema, prioridade, secao, pagina_inicial, pagina_final, texto"
                        " FROM trechos ORDER BY id")
    return {r["id"]: Chunk(**dict(r)) for r in rows}


def load_questions(conn: Conexao, origem: str | None = None) -> list[Question]:
    sql, args = "SELECT * FROM questoes", ()
    if origem is not None:
        sql, args = sql + " WHERE origem = %s", (origem,)
    classificacoes = load_classificacoes(conn)
    result = []
    for r in conn.execute(sql + " ORDER BY id", args):
        d = dict(r)
        if d["origem"] == "prova" and d["id"] in classificacoes:
            d["doc_id"] = classificacoes[d["id"]]
        result.append(Question(**d))
    return result


def save_classificacao(conn: Conexao, questao_id: str, doc_id: int | None,
                       confianca: str, modelo: str) -> None:
    conn.execute("INSERT INTO classificacoes VALUES (%s, %s, %s, %s) ON CONFLICT (questao_id) DO UPDATE"
                 " SET doc_id = EXCLUDED.doc_id, confianca = EXCLUDED.confianca, modelo = EXCLUDED.modelo",
                 (questao_id, doc_id, confianca, modelo))


def load_classificacoes(conn: Conexao) -> dict[str, int | None]:
    return {r["questao_id"]: r["doc_id"] for r in conn.execute("SELECT questao_id, doc_id FROM classificacoes")}


def cache_get(conn: Conexao, key: str) -> str | None:
    row = conn.execute("SELECT valor FROM cache_respostas WHERE chave = %s", (key,)).fetchone()
    return row["valor"] if row else None


def cache_put(conn: Conexao, key: str, value: str) -> None:
    conn.execute("INSERT INTO cache_respostas (chave, valor) VALUES (%s, %s) ON CONFLICT (chave) DO UPDATE"
                 " SET valor = EXCLUDED.valor, criado_em = now()", (key, value))


def cache_clear(conn: Conexao) -> None:
    conn.execute("DELETE FROM cache_respostas")


def lote_get(conn: Conexao, chave: str) -> str | None:
    """Cache dos lotes de LLM (avaliação); separado de `cache_respostas` para o `ingest` não apagá-lo."""
    row = conn.execute("SELECT valor FROM lote_cache WHERE chave = %s", (chave,)).fetchone()
    return row["valor"] if row else None


def lote_put(conn: Conexao, chave: str, valor: str) -> None:
    conn.execute("INSERT INTO lote_cache VALUES (%s, %s) ON CONFLICT (chave) DO UPDATE SET valor = EXCLUDED.valor",
                 (chave, valor))


def load_temas(conn: Conexao) -> dict[int, tuple[str, str]]:
    """`doc_id → (tema, prioridade)` dos DOCs ingeridos (contribuições de visitantes não são temas)."""
    return {r["doc_id"]: (r["tema"], r["prioridade"])
            for r in conn.execute("SELECT doc_id, tema, prioridade FROM documentos WHERE doc_id < %s ORDER BY doc_id",
                                  (ID_CONTRIBUICAO_MIN,))}


def buscar_vetores(conn: Conexao, consulta: np.ndarray, k: int,
                   permitidos: set[str] | None = None) -> list[tuple[str, float]]:
    """Os `k` trechos de maior produto interno com `consulta` (vetores normalizados: igual ao cosseno).

    `<#>` do pgvector devolve o produto interno negativo; empate desfeito pelo id.
    """
    q = np.asarray(consulta, dtype=np.float32)
    filtro, args = "", [q, q]
    if permitidos is not None:
        filtro, args = " AND id = ANY(%s)", [q, sorted(permitidos), q]
    rows = conn.execute(
        "SELECT id, -(embedding <#> %s) AS pontos FROM trechos WHERE embedding IS NOT NULL" + filtro
        + " ORDER BY embedding <#> %s, id LIMIT %s", (*args, k)).fetchall()
    return [(r["id"], float(r["pontos"])) for r in rows]


def modelo_do_indice(conn: Conexao) -> str | None:
    r = conn.execute("SELECT modelo FROM indice").fetchone()
    return r["modelo"] if r else None


def definir_modelo_do_indice(conn: Conexao, modelo: str) -> None:
    conn.execute("INSERT INTO indice (modelo) VALUES (%s) ON CONFLICT (unica) DO UPDATE SET modelo = EXCLUDED.modelo",
                 (modelo,))
