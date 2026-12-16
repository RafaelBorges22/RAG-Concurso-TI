# RAG Concurso TI

Assistente de estudo para concursos de TI (Analista — Desenvolvimento de Sistemas) construído como **RAG**
(Retrieval-Augmented Generation) sobre 25 PDFs de material próprio. Ele responde perguntas **somente** com base no
material e cita a fonte de cada afirmação (`DOC 08, p. 12, Teoria essencial`).

> Status: **Plano 1 concluído**: ingestão, busca híbrida e perguntas com citações via linha de comando.
> Próximas etapas: provas reais e avaliação, simulados e desempenho, questões geradas por IA, interface web e demo online.

## Como funciona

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
  cli.py                 comandos ingest / buscar / perguntar
docs/superpowers/        design e planos de implementação
```
