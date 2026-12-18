# Postgres com pgvector no lugar do SQLite

Data: 2026-12-18. Status: rascunho para aprovação.

## Intenção

O dono quer o projeto com um banco de verdade, Postgres, no lugar dos arquivos SQLite. A busca por similaridade
passa a ser feita pelo próprio banco, com pgvector. O resultado esperado é uma arquitetura mais próxima da de
produção, com dois containers (banco e aplicação), que também serve de vitrine de RAG com pgvector.

## Objetivos

- Material (documentos, trechos, questões), cache de respostas, classificações e histórico de estudo no Postgres.
- Embeddings dos trechos numa coluna `vector` (pgvector); a busca vetorial vira uma consulta SQL.
- `docker compose up` sobe `postgres` (com pgvector) e `rag`; os dados do banco ficam num volume.
- O histórico real do dono (`data/desempenho.db`) e o que é caro de refazer no `data/rag.db` (classificações feitas
  pelo LLM, questões de provas importadas, cache de lotes da avaliação) passam para o Postgres por um comando.
- O site público continua sem gravar nada de visitante.

## Fora do escopo

- Trocar o BM25 pela busca textual do Postgres (`tsvector`). Isso mudaria o ranking das respostas e exigiria refazer
  a avaliação do RAG (opção C, descartada).
- Manter o SQLite como alternativa. Os dois bancos em paralelo dobrariam o código e os testes.
- ORM. O código continua com SQL escrito à mão, no mesmo estilo de hoje.
- Índice aproximado (HNSW/IVFFlat). São cerca de 500 trechos: a busca exata é rápida e dá o mesmo resultado de hoje.

## Anti-objetivos (seria um fracasso mesmo funcionando)

- Respostas do chat diferentes das de hoje para a mesma pergunta, ou seja, ranking diferente.
- Perder o histórico de estudo ou as classificações já feitas pelo LLM.
- Visitante do site público conseguir gravar no banco.
- Chave do banco (`DATABASE_URL` com senha) aparecer em log, erro ou repositório.

## Abordagens consideradas

| | Postgres guarda | Vetores | BM25 |
|---|---|---|---|
| A | dados | arquivo `data/index/` | memória |
| **B (escolhida)** | dados + embeddings | **pgvector, em SQL** | memória |
| C | dados + embeddings | pgvector | `tsvector` do Postgres |

O dono escolheu a B: mostra o pgvector sem mudar a qualidade das respostas.

## Decisões do dono

- Postgres no lugar do SQLite, sem manter o SQLite.
- Opção B: pgvector para os vetores, BM25 continua em memória.

## Desenho

### Banco

- Um banco Postgres 17 com a extensão `vector`, imagem `pgvector/pgvector:pg17`.
- Dois schemas: `material` (documentos, trechos, questões, classificações, caches) e `estudo` (simulados,
  simulado_questoes, respostas, revisão). Mantêm a separação que hoje existe entre `rag.db` e `desempenho.db`.
- As tabelas e colunas mantêm os nomes de hoje. Diferenças:
  - `material.trechos.embedding vector(384)`: a dimensão do `intfloat/multilingual-e5-small`. Uma tabela
    `material.indice` guarda o nome do modelo de embeddings; se o modelo configurado mudar, a ingestão reprocessa tudo,
    como hoje acontece com o `meta.json` do índice.
  - Campos JSON (`alternativas`, `trechos_fonte`, `filtros`) viram `jsonb`.
  - Ids automáticos com `GENERATED ALWAYS AS IDENTITY`; `lastrowid` vira `RETURNING id`.
  - `INSERT OR REPLACE` vira `INSERT ... ON CONFLICT DO UPDATE`; `GLOB` vira expressão regular; datas com `now()`.
- O schema é criado com `CREATE ... IF NOT EXISTS` ao conectar, como hoje. Sem ferramenta de migração por enquanto.

### Busca

- A busca vetorial usa o produto interno (`<#>`), que equivale ao produto escalar de hoje porque os vetores já são
  normalizados: mesmo ranking.
- Filtros por DOC e por seção: o conjunto de ids permitidos continua sendo calculado em Python (a normalização de
  seção é a mesma de hoje) e vai para a consulta como `id = ANY(%s)`.
- Os trechos continuam carregados em memória ao iniciar, porque o BM25 precisa deles. O `VectorIndex` em NumPy e a
  pasta `data/index/` deixam de existir.

### Conexões e transações

- Driver `psycopg` 3 com `psycopg_pool` na API; a CLI abre uma conexão simples.
- Configuração por `DATABASE_URL`. `DATA_DIR`, `HISTORICO_DIR` e o caminho dos `.db` saem.
- O `with conn:` do SQLite (que faz commit) vira `with conn.transaction():`. No psycopg, `with conn:` fecha a conexão,
  então cada uso precisa ser revisto, não só trocado.
- **Site público:** o código de hoje usa um SQLite `:memory:` para montar e corrigir simulados sem gravar. No Postgres,
  as rotas de estudo em modo público rodam dentro de uma transação que termina sempre em `ROLLBACK`. O código de
  estudo continua o mesmo, e nada fica gravado. O id do simulado já é sorteado no modo público, então os números da
  sequência consumidos pelo rollback não importam.

### Ingestão e imagem Docker

- A ingestão deixa de rodar no build da imagem. A imagem leva o modelo de embeddings, os PDFs e as contribuições
  aprovadas, mas não os dados.
- Ao iniciar, o container roda `rag ingest` (que só reprocessa o que mudou pelo hash) e depois `rag servir`, quando
  `INGERIR_AO_INICIAR=true` (decisão 1). Na
  primeira vez com um banco vazio isso leva uns 10 a 15 minutos (medido no build atual); nas seguintes, segundos.
- `docker-compose.yml`: serviço `postgres` com volume, senha vinda do `.env`, porta só em `127.0.0.1`; o `rag` espera o
  banco ficar saudável (`healthcheck` + `depends_on: condition: service_healthy`).

### Migração do que já existe

- Comando `rag migrar-sqlite [--rag-db data/rag.db] [--desempenho-db data/desempenho.db]`:
  - copia simulados, respostas e revisão, mantendo os ids e ajustando as sequências;
  - copia as classificações, o cache de lotes da avaliação e as questões de provas importadas (os PDFs das provas
    só existem na máquina do dono);
  - não copia documentos, trechos nem questões do material: o `rag ingest` refaz;
  - recusa rodar se o destino já tiver histórico, para não duplicar; não apaga nem altera os arquivos `.db`.

### Deploy público

- O Space do Hugging Face roda um container só, então o banco fica no Neon (plano gratuito, tem pgvector).
  `DATABASE_URL` vira segredo do Space. O cadastro no Neon é feito pelo dono.
- No modo público o banco recebe só leitura do material e transações desfeitas no estudo (veja as decisões 1 a 4).

### Testes

- Rodam contra um Postgres de verdade: uma fixture de sessão sobe `pgvector/pgvector:pg17` com `testcontainers`, ou usa
  `TEST_DATABASE_URL` se estiver definido (CI). Cada teste ganha um banco novo, criado a partir de um template.
- Os testes que hoje usam `db.connect(":memory:")` passam a usar a fixture.
- Docker Desktop precisa estar aberto para rodar `pytest`.

### Documentação

- README: arquitetura com os dois containers, `DATABASE_URL`, como migrar o histórico, instalação sem Docker (Postgres
  local com pgvector, ou só o banco pelo compose), deploy com Neon.

## Decisões tomadas na revisão do design (do implementador; o dono pode corrigir)

1. **Quem ingere no Neon:** o Space não ingere. O workflow de imagem, depois de publicar a imagem, roda `rag ingest`
   contra o Neon com o segredo `DATABASE_URL_INGESTAO` (usuário dono do schema). Assim as contribuições aprovadas
   chegam ao Neon pelo mesmo caminho de hoje (merge → build). O container só ingere ao iniciar quando
   `INGERIR_AO_INICIAR=true`, que é o padrão do `docker-compose.yml` local; o Dockerfile do Space o deixa `false`.
2. **Dois usuários no banco:** `DATABASE_URL_INGESTAO` (cria tabelas e grava o material) e o `DATABASE_URL` do Space,
   com o papel `rag_publico`: só `SELECT` no schema `material` e DML no schema `estudo`, usado apenas em transações
   desfeitas. O comando `rag criar-papel-publico` cria esse papel.
3. **Cache no site público:** em modo público, `cache_respostas` não é lido nem gravado. Nenhuma pergunta de
   visitante grava no banco, e o plano gratuito não enche.
4. **Estudo no site público:** continua como hoje. O simulado é montado e corrigido dentro de uma transação desfeita, e
   a correção já não depende do simulado gravado (`simulado_id = None` no modo público). Não há chave estrangeira do
   schema `estudo` para o `material` (hoje também não há).
5. **Ordem da migração:** os ids das questões são estáveis (`mat-<doc>-<n>`, `prv-<prova>-<n>`), então
   `rag migrar-sqlite` pode rodar antes ou depois do `rag ingest`. Classificações e cache de lotes referenciam esses ids.
6. **Prova de que o ranking não mudou:** antes de remover o índice em NumPy, um script grava os ids dos 20 primeiros
   trechos de cada pergunta do conjunto de avaliação (busca vetorial pura e híbrida). Um teste compara com a busca nova.
   Empate de pontuação pode trocar a ordem entre itens empatados; fora isso a ordem tem de ser igual.
7. **Neon:** usa o endpoint direto (sem pgbouncer), `prepare_threshold=None` por segurança, e o pool testa a
   conexão antes de usar (`check=ConnectionPool.check_connection`), porque o Neon gratuito suspende quando parado. A
   primeira visita depois disso pode demorar alguns segundos.
8. **CI:** o workflow de hoje não roda testes; continua assim. Os testes rodam na máquina com `testcontainers`.

## Fica para quem constrói

- Pool: tamanho e timeouts.
- Formato exato do template de banco nos testes.
- Ordem dos comandos no entrypoint do container e mensagens de progresso.
