# Postgres com pgvector — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** trocar o SQLite por Postgres (material, caches, classificações e histórico) e a busca vetorial em NumPy por
pgvector, sem mudar o ranking das respostas.

**Architecture:** um banco, dois schemas (`material`, `estudo`), acessados por uma conexão `psycopg` 3 com
`search_path = material, estudo` (os nomes de tabela não colidem). A API usa `psycopg_pool`; no modo público cada
requisição roda em `conn.transaction(force_rollback=True)`. O BM25 continua em memória; os vetores ficam em
`material.trechos.embedding` e a busca vetorial é `ORDER BY embedding <#> %s`.

**Tech Stack:** Python 3.12, psycopg[binary] 3, psycopg-pool, pgvector (Python), testcontainers[postgres], imagem
`pgvector/pgvector:pg17`, FastAPI, Docker Compose.

**Spec:** `docs/superpowers/specs/2026-12-18-postgres-pgvector-design.md`

## Global Constraints

- Postgres 17 com a extensão `vector`; imagem `pgvector/pgvector:pg17` no compose e nos testes.
- Schemas `material` (documentos, trechos, questoes, cache_respostas, classificacoes, lote_cache, indice) e `estudo`
  (simulados, simulado_questoes, respostas, revisao). Nomes de tabela e coluna mantidos.
- Campos JSON (`alternativas`, `trechos_fonte`, `filtros`) em `jsonb`; ids automáticos `GENERATED ALWAYS AS IDENTITY`.
- Configuração por `DATABASE_URL` (`SecretStr`); a senha nunca aparece em log, erro, `repr` nem repositório.
- `INGERIR_AO_INICIAR` (padrão `true` no compose local, `false` no Dockerfile do Space).
- Modo público: nenhuma escrita persiste (estudo em transação desfeita; `cache_respostas` nem lido nem gravado).
- O SQLite sai de vez, exceto como fonte de leitura do `rag migrar-sqlite`, que abre os `.db` só para leitura
  (`mode=ro`) e nunca os altera.
- Nunca tocar `data/rag.db`, `data/index/` nem `data/desempenho.db` do dono, exceto lendo-os no teste manual da Task 4.
- Fins de linha: CRLF em README.md, cli.py, config.py, answer.py, llm/client.py, models.py se já estiver; LF nos demais
  e nos arquivos novos. Preservar o que cada arquivo já usa.
- Commits só quando o dono pedir: cada "Commit" abaixo é uma mensagem sugerida, no formato "1. feat: ... 2. ...".
- Docker Desktop aberto é pré-requisito para `pytest` (testcontainers) a partir da Task 1.

## Review Focus

1. Neon suspenso ou conexão caída no pool → a próxima requisição reconecta em vez de dar 500 (pool com
   `check=ConnectionPool.check_connection`; teste na Task 3 derrubando a conexão com `pg_terminate_backend`).
2. `DATABASE_URL` com senha em mensagem de erro (banco fora do ar ao iniciar) → mensagem sem a senha (teste Task 1).
3. API iniciada com banco vazio (antes do primeiro `rag ingest`) → mesmo erro amigável de hoje ("Rode `rag ingest`
   primeiro"), não traceback (teste Task 2).
4. `rag migrar-sqlite` rodado duas vezes → a segunda recusa sem duplicar nada (teste Task 4).
5. Modelo de embeddings trocado → a ingestão reprocessa todos os documentos (teste Task 2).

---

### Task 1: camada de dados no Postgres (vetores ainda em NumPy)

**Files:**
- Modify: `pyproject.toml`/`uv.lock` (deps), `src/rag_concursos/config.py`, `src/rag_concursos/storage/db.py`,
  `src/rag_concursos/storage/desempenho_db.py`, `src/rag_concursos/ingest.py`, `src/rag_concursos/answer.py`,
  `src/rag_concursos/avaliacao.py`, `src/rag_concursos/classificacao.py`, `src/rag_concursos/estudo/respostas.py`,
  `src/rag_concursos/index/hybrid.py`, `src/rag_concursos/api/app.py`, `src/rag_concursos/cli.py`
- Test: `tests/conftest.py` e todos os testes que usam `db.connect`/`ddb.connect` (lista: test_answer, test_api,
  test_avaliacao, test_bm25_hybrid, test_classificacao, test_cli, test_config, test_contribuicoes_leitor, test_db,
  test_desempenho, test_desempenho_db, test_fixes_revisao, test_ingest, test_respostas)

**Interfaces:**
- Produces:
  - `db.conectar(url: str) -> psycopg.Connection` — `autocommit=True`, `row_factory=dict_row`,
    `search_path = material, estudo`. Substitui `db.connect` e `ddb.connect`.
  - `db.preparar(conn) -> None` — `CREATE EXTENSION IF NOT EXISTS vector`, os dois schemas e todas as tabelas
    (schema-qualificadas). Chamado pelos comandos da CLI e por `create_app` fora do modo público.
  - Todas as funções de `db` e `desempenho_db` mantêm nome e parâmetros, com `conn: psycopg.Connection`.
  - `Settings.database_url: SecretStr` (padrão `postgresql://rag:rag@localhost:5432/rag`). Saem `db_path`,
    `desempenho_db`, `historico_dir`. `index_dir` e `data_dir` ficam até a Task 2.
  - Fixtures em `tests/conftest.py`: `postgres_url` (sessão: `TEST_DATABASE_URL` ou testcontainers
    `pgvector/pgvector:pg17`, com um banco modelo `rag_modelo` já preparado), `banco_url` (por teste:
    `CREATE DATABASE t_<hex> TEMPLATE rag_modelo`, removido no fim), `conn` (conectado a `banco_url`). O fixture
    `settings` passa a usar `database_url=banco_url`.

- [ ] **Step 1: deps.** `py -m uv add "psycopg[binary]" psycopg-pool pgvector` e `py -m uv add --dev "testcontainers[postgres]"`.
- [ ] **Step 2: testes que falham (test_db.py, test_desempenho_db.py, test_config.py):**
  - os testes atuais desses arquivos, trocando `db.connect(":memory:")` pelo fixture `conn`;
  - `test_ids_de_simulado_vem_da_sequencia`: dois `criar_simulado` seguidos devolvem ids crescentes;
  - `test_transacao_desfaz_resposta_e_revisao_juntas`: erro dentro de `registrar_resposta` (resposta repetida) não
    deixa linha em `revisao` (mantém o comportamento do `with conn:` de hoje, agora com `conn.transaction()`);
  - `test_settings_nao_mostra_a_senha`: `"segredo" not in repr(Settings(database_url="postgresql://u:segredo@h/db"))`;
  - `test_banco_fora_do_ar_da_erro_sem_senha`: `db.conectar("postgresql://u:segredo@127.0.0.1:1/x")` levanta
    `BancoIndisponivel` cuja mensagem contém `127.0.0.1` e não contém `segredo`.
- [ ] **Step 3: rodar.** `py -m uv run pytest -q tests/test_db.py tests/test_desempenho_db.py tests/test_config.py`
  Expected: FAIL (conftest sem `conn`, `conectar` inexistente).
- [ ] **Step 4: implementar** `db.py` e `desempenho_db.py` no Postgres. Placeholders `%s`; `INSERT OR REPLACE` →
  `ON CONFLICT (...) DO UPDATE`; o `GLOB` de `replace_prova_questions` → `substr(id, %s) ~ '^[0-9]+$'`;
  `lastrowid` → `RETURNING id`; `with conn:` → `with conn.transaction():` (no psycopg, `with conn:` FECHA a conexão:
  revisar cada uso, inclusive em `estudo/respostas.py`); `sqlite3.IntegrityError` → `psycopg.errors.UniqueViolation`;
  `datetime('now')` → `now()`. `BancoIndisponivel(Exception)` em `db.py`, criada a partir de `psycopg.OperationalError`
  com a mensagem montada só com host e porta.
- [ ] **Step 5: callers.** Trocar `db.connect(s.db_path)`/`ddb.connect(...)` por `db.conectar(s.database_url.get_secret_value())`
  em cli, app, ingest e testes; `_bancos` em app.py passa a abrir uma conexão só e devolver `(conn, conn)`. O modo público
  continua com o comportamento atual até a Task 3: usar, só para o histórico, uma conexão aberta com
  `conn.transaction(force_rollback=True)` ao redor da rota.
- [ ] **Step 6: rodar tudo.** `py -m uv run pytest -q` Expected: mesma contagem de hoje (345 passed) mais os testes
  novos, nenhum falho.
- [ ] **Step 7: Commit** `1. refactor: material e histórico no Postgres (psycopg 3)`

### Task 2: vetores no pgvector

**Files:**
- Modify: `src/rag_concursos/storage/db.py`, `src/rag_concursos/ingest.py`, `src/rag_concursos/index/hybrid.py`,
  `src/rag_concursos/cli.py`, `src/rag_concursos/api/app.py`, `src/rag_concursos/config.py`
- Delete: `src/rag_concursos/index/vector_store.py`, `tests/test_vector_store.py`
- Create: `scripts/gravar_ranking.py`, `tests/dados/ranking_referencia.json`, `tests/test_pgvector.py`

**Interfaces:**
- Consumes: `db.conectar`, `db.preparar`, fixtures da Task 1.
- Produces:
  - `material.trechos.embedding vector` (sem dimensão fixa: sem índice aproximado não precisa, e o `FakeEmbedder` dos
    testes tem outra dimensão; desvio consciente do `vector(384)` do spec). `pgvector.psycopg.register_vector` em
    `db.conectar`.
  - `material.indice (modelo text NOT NULL)`, uma linha.
  - `db.replace_document(conn, meta, file_hash, chunks, questions, vetores: np.ndarray | None) -> list[str]`.
  - `db.buscar_vetores(conn, consulta: np.ndarray, k: int, permitidos: set[str] | None) -> list[tuple[str, float]]`:
    pontuação = produto interno (`-(embedding <#> %s)`), ordem decrescente, empate desfeito por `id`; com
    `permitidos`, `WHERE id = ANY(%s)`.
  - `db.modelo_do_indice(conn) -> str | None`, `db.definir_modelo_do_indice(conn, modelo: str) -> None`.
  - `ingest_documents(docs_dir, conn, embedder, contribuicoes_dir=None) -> IngestReport` (sai `index_dir`). Modelo
    diferente do gravado → todos os hashes conhecidos são ignorados e tudo é reprocessado.
  - `HybridRetriever(chunks, buscar_vetores: Callable[[np.ndarray, int, set[str] | None], list[tuple[str, float]]], bm25, embedder)`
  - `build_retriever(abrir: Callable[[], AbstractContextManager[psycopg.Connection]], embedder) -> HybridRetriever`;
    levanta `RuntimeError("Índice não encontrado. Rode `rag ingest` primeiro.")` sem trechos ou sem linha em `indice`.
  - Saem `Settings.index_dir` e a pasta `data/index/`.

- [ ] **Step 1: referência de ranking (antes de mexer em código).** `scripts/gravar_ranking.py` usa o código ATUAL
  (`VectorIndex` + `data/index` + `data/rag.db`, só leitura) e grava em `tests/dados/ranking_referencia.json`, para os
  enunciados das questões de material com gabarito: `{"pergunta": ..., "vetorial": [20 ids], "hibrida": [5 ids]}`.
  Rodar uma vez: `py -m uv run python scripts/gravar_ranking.py`. Expected: arquivo com uma entrada por questão (230).
- [ ] **Step 2: testes que falham (tests/test_pgvector.py):**
  - `test_busca_vetorial_igual_ao_produto_escalar`: 50 vetores aleatórios normalizados (semente fixa) gravados; para 10
    consultas, a ordem dos 20 primeiros ids é igual à de `np.argsort(-(V @ q))`;
  - `test_permitidos_filtra_no_banco`: com `permitidos={"a","c"}` só voltam `a` e `c`;
  - `test_troca_de_modelo_reprocessa_tudo` (ingest com `FakeEmbedder` de nome "x", depois "y" → `processados` contém
    todos os docs na segunda vez);
  - `test_api_sem_ingest_da_erro_amigavel`: `create_app` com banco preparado e vazio, `POST /api/perguntar` → 503 com
    "Rode `rag ingest` primeiro" (mesma resposta de hoje quando falta o índice);
  - `test_ranking_igual_ao_de_antes` (marcado `slow`): ingere `Documents/` com o embedder real no banco de teste e
    compara com `ranking_referencia.json` — `vetorial` igual por posição, tolerando troca só entre ids com pontuação
    a menos de 1e-6; `hibrida` igual.
- [ ] **Step 3: rodar** `py -m uv run pytest -q tests/test_pgvector.py` Expected: FAIL.
- [ ] **Step 4: implementar** as interfaces acima; adaptar `tests/test_ingest.py`, `tests/test_bm25_hybrid.py` e o
  fixture `retriever_doc01`; apagar `vector_store.py` e seu teste.
- [ ] **Step 5: rodar** `py -m uv run pytest -q` e depois `py -m uv run pytest -q -m slow tests/test_pgvector.py`
  Expected: tudo passa; o teste lento leva ~15 min (ingestão real).
- [ ] **Step 6: Commit** `1. feat: busca vetorial no pgvector, sem índice em arquivo`

### Task 3: modo público e pool de conexões

**Files:**
- Modify: `src/rag_concursos/api/app.py`, `src/rag_concursos/answer.py`, `src/rag_concursos/cli.py`
- Test: `tests/test_api.py`, `tests/test_answer.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `db.conectar`, `build_retriever(abrir, ...)`.
- Produces:
  - `create_app` abre um `psycopg_pool.ConnectionPool(url, min_size=1, max_size=10, check=ConnectionPool.check_connection,
    kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": None},
    configure=<register_vector + search_path>, open=True)` (`prepare_threshold=None`: seguro com o Neon) e o fecha no `lifespan`. Toda rota pega a
    conexão do pool. Em modo público, a conexão de cada rota de estudo roda em `conn.transaction(force_rollback=True)`;
    fora dele, `db.preparar` roda uma vez ao criar o app.
  - `answer_question(..., usar_cache: bool = True)`; a API passa `usar_cache=not settings.modo_publico`.
  - `rag criar-papel-publico --senha-env VAR` cria (ou atualiza a senha de) `rag_publico`: `USAGE` nos dois schemas,
    `SELECT` em `material.*`, `SELECT, INSERT, UPDATE, DELETE` em `estudo.*` e `USAGE` nas sequências de `estudo`.
    A senha vem da variável de ambiente nomeada (nunca da linha de comando).

- [ ] **Step 1: testes que falham:**
  - `test_publico_nao_grava_nada_no_banco`: modo público; cria simulado, responde e pergunta; depois disso
    `SELECT count(*)` em `estudo.simulados`, `estudo.respostas`, `estudo.revisao`, `material.cache_respostas` = 0;
  - `test_publico_funciona_com_papel_somente_leitura`: cria o papel com `rag criar-papel-publico`, monta o app em modo
    público com a URL desse papel e repete o fluxo acima com status 200/201;
  - `test_pool_reconecta_depois_de_queda`: `pg_terminate_backend` em todas as conexões do papel do app; a requisição
    seguinte responde 200;
  - `test_answer_sem_cache_nao_le_nem_grava`: com `usar_cache=False`, uma resposta já em cache não é usada e nada é gravado.
- [ ] **Step 2: rodar** `py -m uv run pytest -q tests/test_api.py tests/test_answer.py tests/test_cli.py` Expected: FAIL.
- [ ] **Step 3: implementar.** Substitui o arranjo provisório da Task 1 no modo público.
- [ ] **Step 4: rodar** `py -m uv run pytest -q` Expected: tudo passa.
- [ ] **Step 5: Commit** `1. feat: pool de conexões e site público sem escrita no banco`

### Task 4: `rag migrar-sqlite`

**Files:**
- Create: `src/rag_concursos/storage/migrar_sqlite.py`, `tests/test_migrar_sqlite.py`
- Modify: `src/rag_concursos/cli.py`

**Interfaces:**
- Consumes: `db.conectar`, `db.preparar`.
- Produces:
  - `migrar(rag_db: Path, desempenho_db: Path, conn) -> dict[str, int]` (contagem por tabela). Copia
    `questoes` com `origem='prova'`, `classificacoes`, `lote_cache` (de `rag_db`) e `simulados`, `simulado_questoes`,
    `respostas`, `revisao` (de `desempenho_db`) mantendo os ids (`OVERRIDING SYSTEM VALUE`) e ajustando as sequências
    com `setval`. Tudo numa transação. Arquivo ausente = pula aquela parte. JSON em texto → `jsonb`; `correta`
    inteiro → boolean.
  - `MigracaoRecusada(Exception)` quando `estudo.simulados` ou `estudo.respostas` já tiverem linhas.
  - CLI: `rag migrar-sqlite [--rag-db data/rag.db] [--desempenho-db data/desempenho.db]`, imprime as contagens.

- [ ] **Step 1: testes que falham** (os `.db` de origem criados no `tmp_path` com o schema SQLite antigo, copiado
  como constante no próprio teste):
  - `test_migra_historico_mantendo_ids`: simulado id 7 com 2 questões, 3 respostas, 1 revisão → mesmos ids e valores;
    um `criar_simulado` depois devolve id 8;
  - `test_migra_classificacoes_provas_e_lotes`;
  - `test_nao_migra_material` (questões `origem='material'` e trechos ficam de fora);
  - `test_segunda_migracao_e_recusada` → `MigracaoRecusada`, nada duplicado;
  - `test_arquivos_de_origem_nao_mudam`: hash dos dois `.db` igual antes e depois.
- [ ] **Step 2: rodar** `py -m uv run pytest -q tests/test_migrar_sqlite.py` Expected: FAIL.
- [ ] **Step 3: implementar.** Abrir o SQLite com `sqlite3.connect(f"file:{p}?mode=ro", uri=True)`.
- [ ] **Step 4: rodar** `py -m uv run pytest -q` Expected: tudo passa.
- [ ] **Step 5: teste manual** com os dados reais do dono, num banco descartável: subir só o Postgres do compose
  (Task 5) ou um container de teste, `rag ingest`, `rag migrar-sqlite`, conferir em `/api/desempenho` que o
  desempenho bate com o de antes. Os `.db` originais ficam intactos.
- [ ] **Step 6: Commit** `1. feat: rag migrar-sqlite para trazer histórico e classificações`

### Task 5: Docker, compose, Space, CI e documentação

**Files:**
- Create: `docker/iniciar.sh`
- Modify: `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `deploy/huggingface/Dockerfile`,
  `deploy/huggingface/README.md`, `.github/workflows/imagem.yml`, `README.md` (CRLF)

**Interfaces:**
- Consumes: `INGERIR_AO_INICIAR`, `DATABASE_URL`, `rag ingest`, `rag servir`, `rag criar-papel-publico`, `rag migrar-sqlite`.
- Produces:
  - Dockerfile: sem `RUN rag ingest`; baixa o modelo no build
    (`python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-small')"`);
    `ENTRYPOINT ["/app/docker/iniciar.sh"]`, que roda `rag ingest` se `INGERIR_AO_INICIAR=true` e depois
    `exec rag servir --host 0.0.0.0 --port 8000`.
  - Compose: serviço `postgres` (`pgvector/pgvector:pg17`, `POSTGRES_USER=rag`, `POSTGRES_DB=rag`,
    `POSTGRES_PASSWORD=${POSTGRES_SENHA:?defina POSTGRES_SENHA no .env}`, volume `pgdados`, porta `127.0.0.1:5432:5432`,
    `healthcheck` com `pg_isready -U rag`); `rag` com `DATABASE_URL=postgresql://rag:${POSTGRES_SENHA}@postgres:5432/rag`,
    `INGERIR_AO_INICIAR=true`, `depends_on: postgres: condition: service_healthy`. Sai o volume `historico`.
  - Space: `ENV INGERIR_AO_INICIAR=false`; `DATABASE_URL` (papel `rag_publico` no Neon) é segredo do Space.
  - `imagem.yml`: depois do push da imagem e antes de reiniciar o Space, passo condicional (`env.TEM_BANCO == 'true'`,
    com `TEM_BANCO: ${{ secrets.DATABASE_URL_INGESTAO != '' }}` no job) que roda
    `docker run --rm -e DATABASE_URL ${IMAGEM}:${GITHUB_SHA} rag ingest`, com o segredo só no `env` desse passo.
  - README: diagrama Mermaid com os dois containers; `.env` com `POSTGRES_SENHA`; instalação sem Docker (só o banco
    pelo compose: `docker compose up -d postgres`); como migrar o histórico; deploy com Neon (criar projeto, ativar
    `vector`, `rag criar-papel-publico`, os segredos `DATABASE_URL_INGESTAO` no GitHub e `DATABASE_URL` no Space);
    privacidade (a senha fica só no `.env` e nos segredos).

- [ ] **Step 1:** `docker compose build` passa; `docker compose up` sobe os dois serviços, o `rag` espera o banco, ingere
  (~15 min na primeira vez) e responde em `http://localhost:8000/api/config`; um segundo `up` ingere em segundos.
- [ ] **Step 2:** YAML do workflow revisado (sem `actionlint` na máquina).
- [ ] **Step 3: Commit** `1. feat: compose com Postgres e ingestão ao iniciar 2. ci: ingestão no banco público depois do build 3. docs: Postgres, migração e deploy com Neon`
