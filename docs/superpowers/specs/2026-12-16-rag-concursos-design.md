# RAG de estudo para concursos de TI: documento de design

Data: 2026-12-16
Status: rascunho para aprovação

## 1. Intenção e porquê

Um assistente de estudo para concursos de TI (cargo Analista, Desenvolvimento de Sistemas), construído como RAG sobre material próprio do autor:

- **Uso pessoal:** estudar perguntando ao material, fazer simulados por tema no estilo das bancas e acompanhar o desempenho para saber onde focar.
- **Portfólio:** demonstrar um RAG bem-feito (ingestão estruturada, busca híbrida, citações, avaliação com métricas reais) e publicá-lo online **sem custo**.

O fluxo é rodar e validar localmente primeiro, depois publicar uma versão demo.

## 2. Fontes de dados

### 2.1 Material de estudo: `Documents/` (25 PDFs, ~500 páginas, autoria do usuário, publicável)

- Texto extraível com `pypdf`, sem OCR.
- Cabeçalho fixo em cada documento: `DOC NN. <Tema>`, linha `Concursos de TI: Desenvolvimento de Sistemas | Prioridade: A|B|M | Questões no levantamento: N`.
- Rodapé repetido a remover: `Material de estudo. Confira leis, versões e normas na fonte oficial. Página N`, além da repetição do cabeçalho `DOC NN. <Tema>` em cada página.
- Esqueleto fixo de 7 seções de topo, que devem ser reconhecidas **pelo nome**, e não pelo padrão "número + ponto", que colide com listas internas como "6. DISTINCT":
  1. Mapa do tema
  2. Teoria essencial
  3. Tabelas de comparação
  4. Pegadinhas de banca
  5. Questões inéditas (questões "(estilo <Banca>)", alternativas (A)–(E)), seguidas de **Gabarito comentado** (comentário por alternativa)
  6. Resumo de revisão
  7. Checklist
- DOC 25 (Provas discursivas) não tem questões objetivas. A prioridade pode ter texto extra, como "A (se houver discursiva)".

### 2.2 Provas reais: `ProvasEGabaritos/` (7 provas + 7 gabaritos, ~385 questões objetivas)

| Órgão | Banca | Ano | Status do gabarito | Observação |
|---|---|---|---|---|
| IBGE | FGV | 2016 | **Preliminar** | Gabarito com vários cargos; bloco "Analista - Análise de Sistemas/ Desenvolvimento de Aplicações - Web Mobile – Tipo 1" |
| UNICENTRO | (a confirmar no PDF) | 2023 | a confirmar | |
| UNESP | Vunesp | 2025-26 | a confirmar | |
| BRDE | Fundatec | 2025 | Definitivo | Vários cargos; bloco "C.08 - Analista de Sistemas - Subárea Desenvolvimento de Sistemas" |
| IFSP | (a confirmar) | 2025 | Definitivo | |
| MPU | FGV | 2025 | **Preliminar** | Vários cargos; bloco "A06 - Analista do MPU - Desenvolvimento de Sistemas - TIPO 1"; prova é Tipo 1 Branca (confere) |
| CRA-SP | Quadrix | 2025 | a confirmar | |

- Texto extraível em todos os 14 arquivos.
- Os PDFs contêm uma linha de marca d'água `pcimarkpci <base64>` que aparenta codificar o IP e a data/hora de download do usuário. Ela **deve ser removida** na extração e os PDFs **nunca** vão para o repositório.
- Os formatos de gabarito variam ("1 2 3 … / C E D …" em grade; "01 - A 02 - C …" em lista). Há erros de digitação na fonte (ex.: IBGE "61 61 63"), então o parser deve ser tolerante e validar a contagem contra o número de questões da prova.
- Provas incluem questões de Português, Inglês, Raciocínio lógico e Legislação, que têm DOCs correspondentes (19–24).

## 3. Objetivos

1. **Perguntar ao material:** resposta em português, fundamentada **só** nos trechos recuperados, com citação (`DOC 08, p. 12, seção Teoria essencial`). Filtro opcional por tema/DOC. Se não houver base suficiente, responde que o material não cobre.
2. **Banco de questões** com três origens, cada uma identificada na interface:
   - `prova`: questões reais com gabarito oficial (selo "gabarito preliminar" quando for o caso);
   - `material`: questões inéditas dos PDFs, com gabarito comentado;
   - `ia`: questões geradas no estilo de uma banca, com explicação e trecho-fonte.
3. **Simulados:** usuário escolhe tema(s), banca(s), origem(ns) e quantidade. Opção "distribuição real" que segue a proporção de temas observada nas 7 provas. Ao responder, mostra gabarito, explicação e trecho do material.
4. **Desempenho:** registra cada resposta; mostra acerto por tema e por banca, histórico, e lista de **revisão de erros**. Uma questão sai da revisão após 2 acertos seguidos. Sugestão de foco cruzando acerto baixo com prioridade A/B/M do tema.
5. **Avaliação do RAG:** usar as questões reais como conjunto de teste e reportar métricas no README (ver §8).
6. **Dois modos, um código:** `local` (completo) e `demo` (online gratuito).

## 4. Não-objetivos (por ora)

- Login e multiusuário com dados no servidor.
- OCR.
- Correção automática de provas discursivas. O DOC 25 entra só como material para perguntas.
- Outros cargos, concursos ou upload de documentos pelo visitante.
- App mobile. A interface web deve ser responsiva, mas é só isso.

## 5. Anti-objetivos (fracasso mesmo que "funcione")

- **Gabarito errado apresentado como certo.** Questões de IA só entram após verificação. Gabaritos preliminares são sinalizados. Questões anuladas não entram em simulados.
- **Resposta inventada ou sem fonte.** Toda resposta cita trechos e recusa quando a base não cobre.
- **Questão com enunciado quebrado** (dependente de figura não extraída) aparecendo em simulado.
- **Vazar dados:** chave de API no repositório ou no front-end, PDFs das provas (com marca d'água pessoal) publicados.
- **Gerar custo:** a demo online não pode depender de nada pago, nem estourar a cota gratuita por abuso.

## 6. Restrições

- Máquina de desenvolvimento: Celeron N5095, 16 GB RAM, sem GPU. Embeddings locais na CPU são viáveis. LLM local não é.
- LLM somente via APIs com tier gratuito. Os limites mudam e precisam ser verificados na hora de publicar.
- Python do sistema é 3.14. Usar ambiente virtual com **Python 3.12** para evitar falta de wheels de bibliotecas de ML.
- Portfólio existente em Astro + TypeScript (`C:\Dev\Portifolio`). A demo será linkada de lá.
- Tudo dentro de `C:\Dev\RAG`.

## 7. Abordagens consideradas

| Abordagem | Prós | Contras | Decisão |
|---|---|---|---|
| A. Tudo local (Ollama: LLM + embeddings) | Grátis, offline, sem limites | Na máquina do usuário: respostas em minutos, qualidade fraca em PT; inviável para hospedar de graça | Descartada |
| **B. Python + embeddings locais + LLM via API gratuita** | Stack padrão de RAG (valor de portfólio), bibliotecas maduras de PDF e busca, respostas em segundos | Depende de internet e de cotas gratuitas | **Escolhida pelo usuário** |
| C. Tudo TypeScript (transformers.js + LanceDB/sqlite-vec) | Mesma stack do portfólio | Ecossistema RAG/PDF menos maduro; projeto menos típico para vagas de IA | Descartada |

## 8. Arquitetura

### 8.1 Visão geral

```
Documents/*.pdf ──► ingestão (limpeza, 7 seções, chunks, metadados) ──► trechos ─┐
                         └─► extração de questões inéditas + gabarito comentado ──┤
ProvasEGabaritos/*.pdf + provas.yaml ──► importador (questões + gabarito do cargo) ┤
                                          └─► classificação de tema (LLM, 1x) ─────┤
                                                                                    ▼
                         embeddings locais ──► índice vetorial (arquivo) + BM25   SQLite
                                                                                    │
         FastAPI: /perguntar  /simulados  /respostas  /desempenho  /revisao ◄───────┘
                                   ▲
                    Front-end web (SPA) — modo local ou demo
```

### 8.2 Ingestão do material

- Extrai por página, remove cabeçalho/rodapé, guarda o número da página.
- Segmenta pelas 7 seções de topo e, dentro delas, em chunks de tamanho moderado (~300–600 tokens) com pequena sobreposição, sem cortar tabelas de comparação nem cada item de "Pegadinhas" no meio.
- Metadados por chunk: `doc_id` (01–25), `tema`, `prioridade`, `secao`, `pagina_inicial/final`.
- Extrai as questões inéditas da seção 5 e casa cada uma com o seu "Gabarito comentado" → origem `material`, com banca do rótulo "(estilo X)".
- Reindexação incremental por hash do arquivo. Apenas um PDF alterado é reprocessado.

### 8.3 Banco vetorial e busca

- Cada chunk vira um vetor via modelo de embeddings **multilíngue rodando localmente na CPU**. Sugestão inicial: família `multilingual-e5` (small ou base), escolhida pela avaliação (§8.7).
- ~2.000 chunks: o índice cabe em poucos MB. Fica em **arquivo dentro do projeto** (Chroma persistente ou equivalente), sem serviço externo. É gerado localmente e empacotado junto com a demo.
- Na consulta: a pergunta vira vetor (mesmo modelo), busca top-k por similaridade e, em paralelo, BM25 por palavra-chave. Os dois rankings são fundidos (Reciprocal Rank Fusion). Filtros por metadados (tema, seção) aplicados antes do ranking.

### 8.4 Geração de respostas

- Camada de provedor de LLM trocável por configuração (`.env`). Implementar pelo menos Gemini e Groq. O padrão fica a critério do construtor, conforme as cotas vigentes.
- Prompt: responder só com base nos trechos, citar `[DOC NN, p. X]`, declarar quando não houver base.
- Cache de respostas por (pergunta normalizada, filtros).

### 8.5 Importação das provas

- `provas.yaml` declara por prova: arquivo da prova, arquivo do gabarito, órgão, banca, ano, string do cargo/bloco no gabarito, tipo de prova, status (preliminar/definitivo).
- Extrai questões (enunciado, alternativas, número). Casa com o gabarito do bloco certo e valida contagem. Detecta e marca:
  - `anulada` (quando o gabarito indicar);
  - `incompleta` (heurística: referência a figura/imagem/tabela ausente, alternativas faltando, texto-base compartilhado não encontrado). Fica fora de simulados. **Não há curadoria manual** (decisão do usuário): as heurísticas devem ser conservadoras e, na dúvida, descartar. O banco menor é um preço aceito.
- Classifica cada questão em um DOC/tema com o LLM (uma vez, resultado persistido). Sem tela de edição. Classificação de baixa confiança vai para um tema "Geral" em vez de arriscar o tema errado.
- Questões de Português/Inglês que dependem de um texto-base: o texto-base é anexado a cada questão do grupo. Se não for possível identificar o texto com segurança, a questão fica `incompleta`.
- Os textos extraídos das questões reais podem ir para a demo (provas de concurso são públicas, com crédito à banca). Os **PDFs** não.

### 8.6 Questões geradas por IA

- Entrada: tema, banca, trecho(s) de teoria, itens de "Pegadinhas", 2–3 questões reais/inéditas daquela banca como exemplo de estilo.
- Saída estruturada (JSON): enunciado, alternativas A–E, gabarito, comentário por alternativa, ids dos trechos-fonte.
- **Verificação:** segunda chamada independente responde à questão só com o trecho-fonte. Se divergir do gabarito proposto, ou se mais de uma alternativa for defensável, a questão é descartada.
- Gerado em lote no modo local e salvo no banco. A demo usa apenas o banco pré-gerado.

### 8.7 Avaliação

Usando as questões reais (e as inéditas do material). **Avaliação in-sample, aceita pelo usuário:** o material foi escrito a partir dessas mesmas 7 provas, então os números tendem a ser otimistas. O README deve dizer isso explicitamente, em vez de apresentar as métricas como generalização.
- **Recuperação:** % de questões em que um trecho do DOC correto aparece no top-k.
- **Resposta:** % de acerto do RAG respondendo à questão de múltipla escolha vs. gabarito oficial; comparação com o LLM sem RAG.
- Execução em lote com cache e respeito às cotas gratuitas. Relatório em Markdown para o README.

### 8.8 Dados (SQLite, modo local)

- `trechos` (id, doc_id, tema, prioridade, secao, paginas, texto, hash)
- `questoes` (id, origem `prova|material|ia`, orgao, banca, ano, doc_id/tema, enunciado, alternativas JSON, gabarito, comentario, status `ok|preliminar|anulada|incompleta`, trechos_fonte)
- `simulados` (id, criado_em, filtros)
- `respostas` (id, simulado_id, questao_id, alternativa, correta, respondido_em)
- `revisao` (questao_id, acertos_seguidos, ultima_tentativa)

### 8.9 Interface web

- SPA servida pelo próprio FastAPI (um único container no deploy). Telas: Perguntar, Simulado (configurar → responder → resultado com explicações), Desempenho (por tema/banca, sugestão de foco), Revisão de erros.
- Selos visíveis de origem e status das questões.

### 8.10 Modos e deploy gratuito

| | `local` | `demo` |
|---|---|---|
| Desempenho | SQLite | `localStorage` do navegador (sem login, sem dado pessoal no servidor) |
| Geração de questões IA | Sim (lote) | Não (usa banco pré-gerado) |
| Perguntar ao material | Sim | Sim, com limite por IP/dia e cache |
| Chave de API | `.env` local | secret do provedor de hospedagem, só no servidor |

- Hospedagem: **Hugging Face Spaces** (Docker, tier gratuito de CPU). O container leva o índice e o banco de questões prontos e carrega o modelo de embeddings para as consultas.
- O portfólio Astro ganha uma página do projeto com link para a demo.

### 8.11 Repositório e privacidade

- `git init` em `C:\Dev\RAG`. `.gitignore`: `ProvasEGabaritos/`, `.env`, caches, banco local de desempenho, artefatos de índice (exceto o que for publicado de propósito no deploy).
- `Documents/` pode ser versionado (autoria do usuário, publicável).

## 9. Fases de entrega

1. Fundação: repositório, ambiente Python 3.12, estrutura, configuração, testes.
2. Ingestão do material + extração das questões inéditas.
3. Índice e busca híbrida (CLI de busca para inspeção).
4. Perguntar com citações (CLI).
5. Importação das provas + classificação de tema.
6. Avaliação e relatório.
7. Simulados, desempenho e revisão (API + SQLite).
8. Geração e verificação de questões por IA.
9. Interface web.
10. Modo demo, deploy no Hugging Face Spaces e página no portfólio.

## 10. Decisões tomadas pelo usuário

- Avaliação in-sample com as 7 provas, com a limitação explicada no README.
- Sem curadoria manual de questões: tudo automático e conservador.
- O usuário já estuda por fora; a ordem das fases fica a critério do construtor.
- Abordagem B (Python, embeddings locais, LLM via API gratuita).
- Funções: perguntar ao material, simulados por tema no estilo das bancas, desempenho por tema e revisão de erros.
- Usar as 7 provas e gabaritos fornecidos.
- Testar localmente e depois publicar online sem custo.
- Os 25 PDFs são de autoria do usuário e podem ser publicados integralmente.

## 11. Decisões minhas (corrigíveis)

- Segmentação pelas 7 seções nomeadas, busca híbrida com RRF, citação obrigatória e recusa sem base.
- Três origens de questão com selos; verificação dupla para questões de IA; questões incompletas/anuladas fora de simulados.
- Regra de revisão: sai após 2 acertos seguidos.
- Progresso da demo em `localStorage`; questões da demo pré-geradas; limite diário por IP.
- Hugging Face Spaces como hospedagem; SPA servida pelo FastAPI.
- Discursivas fora do escopo; Python 3.12 em ambiente virtual.
- Bancas e status de gabarito marcados "a confirmar" em §2.2 são lidos dos próprios PDFs na importação.
- DOC 24 é um guia sem conteúdo de norma real ("nada aqui descreve o conteúdo de uma norma real"). Questões de legislação das provas (~66) entram em simulados com o gabarito oficial, mas sem "trecho do material" como fonte. A avaliação reporta métricas com e sem elas.

## 12. Deixado ao construtor

- Bibliotecas exatas (Chroma vs. alternativa; sentence-transformers vs. ONNX/fastembed; framework do front-end), desde que respeitem o deploy gratuito e a CPU fraca.
- Modelo de embeddings exato e tamanho de chunk, decididos pela avaliação.
- Provedor de LLM padrão e modelo, conforme as cotas vigentes.
- Heurísticas de parsing das provas e dos gabaritos.
