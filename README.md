# RAG Concurso TI

Assistente de estudo para concursos de TI (Analista — Desenvolvimento de Sistemas) construído como **RAG**
(Retrieval-Augmented Generation) sobre 25 PDFs de material próprio. Ele responde perguntas **somente** com base no
material e cita a fonte de cada afirmação (`DOC 08, p. 12, Teoria essencial`).

> Status: **Planos 1 a 4 concluídos**: ingestão, busca híbrida e perguntas com citações via linha de comando;
> importação das provas reais, classificação por tema e avaliação do RAG; simulados, desempenho e revisão de erros
> (pelo terminal e por uma API local); interface web em React servida pelo `rag servir`.
> Próximas etapas: questões geradas por IA e demo online.

## Como funciona

Explicação didática com diagramas interativos: [`docs/como-funciona.html`](docs/como-funciona.html) (abra no navegador).

```
Documents/*.pdf ──► ingestão (limpeza, 7 seções, trechos, metadados) ──► SQLite (trechos + 230 questões)
                                     │
                                     └─► embeddings locais (multilingual-e5-small, CPU) ──► índice NumPy
pergunta ──► busca híbrida: vetores + BM25 ──► fusão RRF ──► top-5 trechos ──► LLM (Gemini/Groq) ──► resposta + fontes
```

- **Ingestão estruturada.** Todo PDF segue o mesmo esqueleto (Mapa do tema, Teoria essencial, Tabelas de comparação,
  Pegadinhas de banca, Questões inéditas, Resumo de revisão, Checklist). A divisão respeita essas seções e nunca corta
  uma "pegadinha" ao meio. Cada trecho guarda DOC, tema, prioridade (A/B/M), seção e páginas.
- **Busca híbrida.** A busca semântica (embeddings E5 multilíngues) encontra o sentido. O BM25 encontra termos exatos
  como `UNION ALL`, `LGPD` ou `art. 37`. As duas listas são fundidas por Reciprocal Rank Fusion.
- **Respostas fundamentadas.** O LLM recebe só os trechos recuperados e precisa citar `[n]`. Citações inválidas são
  descartadas, e uma resposta sem citação vem com um aviso. Quando o material não cobre a pergunta, a resposta é
  exatamente `O material não cobre esta pergunta.`
- **Custo zero.** Os embeddings rodam na CPU e o LLM usa o tier gratuito de APIs compatíveis com OpenAI, com fallback
  automático Gemini → Groq e cache de respostas.
- **Incremental.** Só PDFs novos, alterados ou removidos são reprocessados (hash por arquivo).

## Instalação

Requisitos: [uv](https://docs.astral.sh/uv/). Ele instala o Python 3.12 sozinho.

```bash
uv sync
cp .env.example .env      # preencha ao menos um provedor de LLM (veja abaixo)
uv run rag ingest         # 1ª vez baixa o modelo de embeddings (~470 MB) e indexa os PDFs
```

### Configurando o LLM (gratuito)

1. Crie uma chave gratuita no [Google AI Studio](https://aistudio.google.com/apikey) e/ou no
   [console da Groq](https://console.groq.com/keys).
2. No `.env`, preencha `GEMINI_API_KEY` + `GEMINI_MODEL` e/ou `GROQ_API_KEY` + `GROQ_MODEL`, usando um modelo
   gratuito vigente (veja os links de modelos no `.env.example`).
3. `LLM_PROVIDERS` define a ordem de tentativa. Se o primeiro estourar a cota, o próximo é usado.

## Uso

```bash
uv run rag buscar "diferença entre UNION e UNION ALL"          # só a busca, sem LLM
uv run rag perguntar "Qual a diferença entre UNION e UNION ALL?"
uv run rag perguntar "O que é ataque man-in-the-middle?" --doc 8
uv run rag perguntar "Quais as pegadinhas de JOIN?" --secao "Pegadinhas de banca"
```

Exemplo real de `buscar`, sobre o índice completo (25 PDFs → 499 trechos):

```
$ uv run rag buscar "ataque man-in-the-middle no Diffie-Hellman" --k 3
[1] DOC 08, p. 20, Checklist (0.0323)
[2] DOC 08, p. 3–4, Teoria essencial (0.0313)
[3] DOC 08, p. 11–12, Tabelas de comparação (0.0280)
```

> Rode os comandos a partir da raiz do projeto: o `.env` e as pastas `Documents/` e `data/` são relativos a ela.

## Estudar

Simulados com as questões do banco (provas reais e questões do material). Questões anuladas ou incompletas nunca
entram; as de gabarito preliminar aparecem com o selo `gabarito preliminar`.

```bash
uv run rag simulado -n 10                       # 10 questões, uma por vez; "s" encerra e mantém as respostas
uv run rag simulado --doc 1 --banca FGV         # filtros repetíveis: --doc, --banca, --origem prova|material|ia
uv run rag simulado --distribuicao-real         # segue a proporção de temas das provas reais
uv run rag simulado --revisao                   # só questões erradas que ainda estão na revisão
uv run rag desempenho                           # acerto por tema e banca, foco sugerido, questões em revisão
uv run rag servir                               # API e interface web em http://127.0.0.1:8000 (--host, --port)
```

Uma questão errada entra na lista de revisão e sai depois de 2 acertos seguidos. O foco sugerido cruza o acerto
baixo com a prioridade A/B/M do tema.

O histórico (simulados, respostas e revisão) fica em `data/desempenho.db`, fora do git, e sobrevive a reconstruir o
`rag.db`. Esses comandos não chamam o LLM; só `POST /api/perguntar` usa o LLM.

Rotas da API (`rag servir`; o gabarito e o comentário só saem depois de a questão ser respondida):

- `GET /api/filtros`
- `POST /api/simulados`
- `GET /api/simulados/{id}`
- `POST /api/respostas`
- `GET /api/desempenho`
- `GET /api/revisao`
- `POST /api/perguntar`

Erros vêm como `{"detail": "texto"}` (inclusive os 422 de validação).

Depois de rodar `rag ingest`, reinicie o `rag servir`: o índice de busca é carregado uma única vez. A primeira resposta
depois de subir o servidor pode demorar, porque o modelo de embeddings é carregado nesse momento.

## Interface web

Uma SPA em React (Vite + TypeScript), em `web/`, com um chat sobre o material (conversas salvas no navegador, barra lateral com o histórico) e as telas Simulado, Desempenho e Revisão. O próprio
`rag servir` entrega a interface junto com a API, num único processo. Requer **Node ≥ 20** só para compilar.

```bash
cd web && npm install && npm run build          # uma vez, e de novo sempre que mudar o front-end
cd .. && uv run rag servir                      # imprime "Interface web: http://127.0.0.1:8000/"; abra essa URL
```

Sem o build (`web/dist/`), o `rag servir` avisa e sobe só a API; a página inicial responde 503 explicando como
compilar. Para outra pasta de build, defina `WEB_DIR`.

Desenvolvimento do front-end (com o `rag servir` rodando em outro terminal):

```bash
cd web
npm run dev                                     # Vite com recarga automática; /api vai por proxy para 127.0.0.1:8000
npm test                                        # testes do front-end (Vitest + Testing Library)
```

## Avaliação

Mede o quanto o RAG ajuda em questões reais de prova.

Pré-requisitos:
- `uv run rag ingest` já rodado: a classificação usa os temas dos DOCs ingeridos e a avaliação usa o índice.
  Sem documentos ingeridos, `classificar` sai com erro antes de chamar o LLM.
- Os PDFs das provas e gabaritos em `ProvasEGabaritos/`. Essa pasta **não** está no repositório (os PDFs têm
  marca d'água com dados de quem baixou) e precisa ser obtida à parte; os nomes de arquivo esperados estão em
  `provas.yaml`.

Passos, a partir da raiz do projeto:

```bash
uv run rag importar-provas   # lê provas.yaml e importa as questões das provas reais
uv run rag classificar       # classifica cada questão de prova no DOC (tema); retoma de onde parou
uv run rag avaliar           # recuperação@k e acerto com/sem RAG; grava docs/avaliacao.md
```

Para um teste rápido antes da rodada completa, `uv run rag avaliar --limite 5` avalia só as primeiras questões de
cada conjunto; o relatório diz que é uma amostra e não deve ser lido como o resultado da avaliação.

`classificar` e `avaliar` usam o LLM e guardam cada resposta já obtida: se a cota acabar, o comando sai com
código 2 (o `avaliar` ainda grava o relatório parcial) e basta rodar de novo mais tarde. O cache da avaliação é
chaveado pelo prompt enviado: depois de reindexar, só o modo com RAG (cujos trechos mudaram) é perguntado de novo.
O resultado fica em
[`docs/avaliacao.md`](docs/avaliacao.md), com N por tabela, por banca, com e sem o DOC 24 (legislação), e só ids de
questões (nunca o texto delas).

> Avaliação in-sample: o material de estudo foi escrito a partir destas mesmas provas, então estes números tendem a ser otimistas e não medem generalização para provas novas.

## Testes

```bash
uv run pytest                      # rápidos (usam embedder e LLM falsos)
uv run pytest -m "slow or not slow"  # inclui a leitura do corpus inteiro
```

## Privacidade

- `ProvasEGabaritos/` **não** é versionado. Os PDFs baixados têm marca d'água com dados de quem baixou.
- O `.env` com as chaves de API não é versionado.
- O material em `Documents/` é de autoria do mantenedor e é publicado junto com o projeto.

## Estrutura

```
src/rag_concursos/
  pdf_text.py            extração e limpeza das páginas
  material/              parser das 7 seções, chunker, questões inéditas
  storage/db.py          SQLite
  index/                 embeddings, índice vetorial, BM25, busca híbrida
  ingest.py              pipeline incremental
  llm/client.py          cliente compatível com OpenAI + fallback
  answer.py              prompt, citações, recusa, cache
  provas/                provas reais: configuração, extrator de questões, gabarito, importador
  classificacao.py       classificação das questões de prova por tema (DOC), com o LLM
  avaliacao.py           recuperação@k e acerto com/sem RAG; relatório em Markdown
  estudo/                simulados: seleção das questões, respostas e revisão, desempenho (lógica pura)
  storage/desempenho_db.py  histórico de estudo em data/desempenho.db
  api/                   API local (FastAPI) usada por `rag servir`; também serve web/dist
  cli.py                 comandos ingest / buscar / perguntar / importar-provas / classificar / avaliar /
                         simulado / desempenho / servir
provas.yaml              provas reais: arquivos, banca, marcadores e formato de cada prova
web/                     interface web (React + Vite + TypeScript): src/paginas, src/componentes, src/api.ts
docs/superpowers/        design e planos de implementação
```
