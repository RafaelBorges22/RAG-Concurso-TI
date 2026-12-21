# RAG Concurso TI

Um assistente de estudo para concursos de TI (Analista — Desenvolvimento de Sistemas).

Você faz uma pergunta e ele responde **usando só o seu material de estudo** (25 PDFs), dizendo de onde tirou cada
informação, por exemplo `DOC 08, p. 12, Teoria essencial`. Se o material não falar do assunto, ele diz isso em vez
de inventar.

Além de responder perguntas, ele monta **simulados** com questões de provas reais, mostra seu **desempenho** por tema
e guarda as questões que você errou para **revisão**.

> Quer entender o funcionamento passo a passo? Abra [`docs/como-funciona.html`](docs/como-funciona.html) no
> navegador: é uma explicação didática com diagramas interativos.

## O que dá para fazer

| Recurso | Para que serve |
|---|---|
| **Chat** | Perguntar sobre o material e receber a resposta com as fontes. |
| **Simulado** | Responder questões de provas reais e do material, uma por vez, com o gabarito comentado. |
| **Desempenho** | Ver seu acerto por tema e por banca, e qual tema estudar primeiro. |
| **Revisão** | Refazer as questões que você errou até acertar duas vezes seguidas. |
| **Contribuir** | Enviar resumos, anotações ou artigos abertos; entram na base só depois da sua aprovação. |

Tudo isso funciona pelo navegador (interface web) ou pelo terminal.

## Como funciona, em 3 ideias

### 1. Preparar o material (feito uma vez)

Os PDFs são lidos, limpos e divididos em trechos pequenos. Cada trecho vira um "vetor" (uma lista de números que
representa o sentido do texto) e tudo é guardado em um banco local.

```mermaid
flowchart LR
    A["📄 25 PDFs<br/>em Documents/"] --> B["Limpeza e divisão<br/>pelas 7 seções do material"]
    B --> C["499 trechos<br/>com DOC, tema, seção e página"]
    C --> D[("Banco SQLite<br/>trechos + questões")]
    C --> E["Modelo de embeddings<br/>(roda no seu PC)"]
    E --> F[("Índice de vetores")]
```

Cada PDF segue o mesmo esqueleto (Mapa do tema, Teoria essencial, Tabelas de comparação, Pegadinhas de banca,
Questões inéditas, Resumo de revisão, Checklist). A divisão respeita essas seções, então uma "pegadinha" nunca é
cortada ao meio. Se você trocar um PDF, só ele é processado de novo.

### 2. Encontrar os trechos certos

Quando você pergunta algo, duas buscas rodam ao mesmo tempo, e cada uma é boa em uma coisa:

```mermaid
flowchart LR
    P["❓ Sua pergunta"] --> S["Busca por sentido<br/>(vetores)<br/><i>acha sinônimos e paráfrases</i>"]
    P --> K["Busca por palavra<br/>(BM25)<br/><i>acha termos exatos:<br/>UNION ALL, LGPD, art. 37</i>"]
    S --> R["Junta as duas listas<br/>(fusão RRF)"]
    K --> R
    R --> T["🏆 Os 5 melhores trechos"]
```

### 3. Responder com as fontes

Os 5 trechos vão para o modelo de linguagem (LLM), que recebe uma ordem clara: responder **só** com aquilo e citar
cada trecho usado.

```mermaid
sequenceDiagram
    actor Você
    participant App as RAG Concursos
    participant LLM as LLM (Gemini ou Groq)
    Você->>App: "Qual a diferença entre UNION e UNION ALL?"
    App->>App: busca os 5 trechos mais relevantes
    App->>LLM: pergunta + trechos numerados [1] a [5]
    LLM-->>App: resposta citando [3] e [5]
    App->>App: confere se as citações existem
    App-->>Você: resposta + fontes (DOC 01, p. 6...)
```

As garantias:

- Citação que não corresponde a nenhum trecho é descartada.
- Resposta sem nenhuma citação aparece com um aviso.
- Se o material não cobre a pergunta, a resposta é `O material não cobre esta pergunta.`

### E o estudo?

Simulado, desempenho e revisão **não usam o LLM**: só o banco de questões e o seu histórico.

```mermaid
flowchart LR
    Q[("Banco de questões<br/>provas reais + material")] --> S["Simulado"]
    S --> R{"Acertou?"}
    R -- sim --> D["Desempenho<br/>por tema e banca"]
    R -- não --> V["Lista de revisão"]
    V -- "2 acertos seguidos" --> D
    V --> S
    D --> F["Sugestão de foco:<br/>acerto baixo + tema prioritário"]
```

Questões anuladas ou incompletas nunca entram. As de gabarito ainda preliminar aparecem com o selo
`gabarito preliminar`.

## Custo

Zero. O modelo de embeddings roda no seu computador, e o LLM usa o plano gratuito do Gemini ou da Groq. Se um
provedor estourar a cota, o outro é usado automaticamente, e respostas repetidas saem de um cache.

## Jeito mais fácil: Docker

Com o Docker você não precisa instalar Python, uv nem Node. O `docker compose` sobe dois containers: o **Postgres**
(com a extensão pgvector), que guarda o material indexado e o seu histórico, e o **rag**, que já vem com a interface
web compilada e o modelo de embeddings, indexa o material no banco ao iniciar e serve o site.

```mermaid
flowchart LR
    N["🌐 navegador<br/>localhost:8000"] --> R["container rag<br/>(API + site)"]
    R -- "ao iniciar: rag ingest<br/>(só o que mudou)" --> P[("container postgres<br/>pgvector")]
    R -- "busca e histórico" --> P
    P --- V[("volume pgdados")]
```

1. Instale o [Docker Desktop](https://www.docker.com/products/docker-desktop/) e deixe-o aberto.
2. Baixe o projeto e crie o arquivo de configuração:

   ```bash
   git clone https://github.com/RafaelBorges22/RAG-Concurso-TI.git
   cd RAG-Concurso-TI
   cp .env.example .env        # no Windows (cmd): copy .env.example .env
   ```

3. No `.env`, invente uma senha para o banco em `POSTGRES_SENHA` e preencha a **sua** chave
   gratuita (veja [Chave do LLM](#chave-do-llm-gratuita)). Se usar só o Groq, deixe `LLM_PROVIDERS=groq`.
4. Suba o sistema:

   ```bash
   docker compose up --build   # a 1ª vez demora: monta a imagem e indexa os PDFs no banco (~15 min)
   ```

5. Abra **http://localhost:8000/**.

```mermaid
flowchart LR
    G["git clone"] --> E[".env com a<br/>sua chave"]
    E --> D["docker compose up --build"]
    D --> N["🌐 localhost:8000"]
```

Bom saber:

- Nem a chave nem a senha do banco entram na imagem: o `docker compose` lê o `.env` só na hora de rodar.
- O banco (material indexado e histórico de simulados, desempenho e revisão) fica no volume `pgdados` e sobrevive a
  parar ou reconstruir os containers. Para apagar tudo: `docker compose down -v`.
- Para parar: `Ctrl+C`, ou `docker compose down` se estiver rodando em segundo plano (`docker compose up -d`).
- Mudou os PDFs ou o código? Rode `docker compose up --build` de novo: a cada início o container reprocessa só os
  PDFs que mudaram, então os inícios seguintes levam segundos.
- O Postgres escuta só em `127.0.0.1:5432`, para os comandos `rag` fora do Docker (veja abaixo).
- A imagem traz só o que está no repositório: as questões das provas reais (`ProvasEGabaritos/`) ficam de fora.

## Instalação sem Docker

Você precisa do [uv](https://docs.astral.sh/uv/), que instala o Python 3.12 sozinho, e de um **Postgres com a
extensão pgvector**. O jeito mais simples é subir só o banco pelo compose (precisa do Docker, mas o `rag` roda na sua
máquina); um Postgres instalado à parte também serve, desde que tenha o pgvector.

```bash
uv sync                          # instala as dependências
cp .env.example .env             # cria o arquivo de configuração
# no .env: POSTGRES_SENHA=suasenha e DATABASE_URL=postgresql://rag:suasenha@localhost:5432/rag
# (na URL, caracteres especiais da senha viram %XX: @ é %40, % é %25)
docker compose up -d postgres    # só o banco, em segundo plano
uv run rag ingest                # prepara o material (a 1ª vez baixa ~470 MB do modelo de embeddings)
```

Com outro Postgres, aponte `DATABASE_URL` para ele: o `rag ingest` cria a extensão, os schemas e as tabelas.

### Veio de uma versão com SQLite?

Até dezembro de 2026 o material ficava em `data/rag.db` e o histórico em `data/desempenho.db`. Para trazer o
histórico (simulados, respostas, revisão), as classificações e as questões das provas importadas, rode uma vez,
depois de configurar o banco:

```bash
uv run rag migrar-sqlite         # lê data/rag.db e data/desempenho.db; outros caminhos: --rag-db e --desempenho-db
uv run rag ingest                # documentos e trechos não são copiados: a ingestão refaz
```

A migração mantém os ids, abre os arquivos `.db` só para leitura (eles não mudam) e se recusa a rodar se o banco já
tiver histórico, para não duplicar nada. A ordem entre os dois comandos não importa.

### Chave do LLM (gratuita)

1. Crie uma chave no [Google AI Studio](https://aistudio.google.com/apikey) e/ou no
   [console da Groq](https://console.groq.com/keys).
2. No `.env`, preencha `GEMINI_API_KEY` + `GEMINI_MODEL` e/ou `GROQ_API_KEY` + `GROQ_MODEL`. Os links para ver os
   modelos gratuitos atuais estão no `.env.example`.
3. `LLM_PROVIDERS` diz qual provedor tentar primeiro.

> Rode os comandos sempre a partir da pasta raiz do projeto.

## Usando pelo navegador

A interface web precisa ser compilada uma vez (requer **Node 20 ou mais novo**):

```bash
cd web && npm install && npm run build
cd .. && uv run rag servir
```

Depois abra **http://127.0.0.1:8000/**. Você verá um chat com uma barra lateral: nela ficam as conversas recentes
(salvas só no seu navegador) e os atalhos para Simulado, Desempenho e Revisão.

Dicas:

- A primeira resposta depois de ligar o servidor demora um pouco, porque o modelo de embeddings está sendo carregado.
- Rodou `rag ingest` de novo? Reinicie o `rag servir` para ele ler o índice novo.
- Sem o build em `web/dist/`, o servidor sobe só a API e a página explica como compilar. Para usar outra pasta,
  defina `WEB_DIR`.

## Usando pelo terminal

```bash
# Perguntar
uv run rag perguntar "Qual a diferença entre UNION e UNION ALL?"
uv run rag perguntar "O que é ataque man-in-the-middle?" --doc 8              # só no DOC 08
uv run rag perguntar "Quais as pegadinhas de JOIN?" --secao "Pegadinhas de banca"
uv run rag buscar "diferença entre UNION e UNION ALL"                         # só mostra os trechos, sem LLM

# Estudar
uv run rag simulado -n 10                  # 10 questões; digite "s" para encerrar
uv run rag simulado --doc 1 --banca FGV    # filtros: --doc, --banca, --origem prova|material|ia
uv run rag simulado --distribuicao-real    # mesma proporção de temas das provas reais
uv run rag simulado --revisao              # só as questões que você errou
uv run rag desempenho                      # acerto por tema e banca, e o foco sugerido
```

Exemplo de `buscar`:

```
$ uv run rag buscar "ataque man-in-the-middle no Diffie-Hellman" --k 3
[1] DOC 08, p. 20, Checklist (0.0323)
[2] DOC 08, p. 3–4, Teoria essencial (0.0313)
[3] DOC 08, p. 11–12, Tabelas de comparação (0.0280)
```

Seu histórico de estudo fica no Postgres (schema `estudo`), separado do material (schema `material`). Ele continua lá
mesmo se você reconstruir o material.

## Avaliação: o RAG ajuda mesmo?

Esta parte mede se o assistente acerta mais questões de prova **com** o material do que **sem** ele. É opcional.

Antes, você precisa:

- ter rodado `uv run rag ingest`;
- ter os PDFs das provas em `ProvasEGabaritos/`. Essa pasta **não** está no repositório, porque os PDFs têm marca
  d'água com dados de quem baixou. Os nomes de arquivo esperados estão em `provas.yaml`.

```bash
uv run rag importar-provas   # importa as questões das provas reais
uv run rag classificar       # descobre o tema (DOC) de cada questão, com o LLM
uv run rag avaliar           # compara com/sem RAG e grava docs/avaliacao.md
```

- `uv run rag avaliar --limite 5` faz um teste rápido com poucas questões.
- Se a cota do LLM acabar no meio, o comando para (código 2) e guarda o que já fez. Rode de novo mais tarde e ele
  continua de onde parou.
- O resultado fica em [`docs/avaliacao.md`](docs/avaliacao.md).

> Atenção: o material foi escrito a partir destas mesmas provas, então os números tendem a ser otimistas e não
> garantem o mesmo resultado em provas novas.

## API

O `rag servir` também oferece uma API local, usada pela interface web. O gabarito e o comentário de uma questão só
aparecem depois que ela é respondida.

| Rota | O que faz |
|---|---|
| `GET /api/filtros` | Temas, bancas e origens disponíveis |
| `POST /api/simulados` | Cria um simulado |
| `GET /api/simulados/{id}` | Abre um simulado |
| `POST /api/respostas` | Registra uma resposta |
| `GET /api/desempenho` | Acerto por tema e banca |
| `GET /api/revisao` | Questões em revisão |
| `POST /api/perguntar` | Pergunta ao material (única rota que usa o LLM) |
| `GET /api/config` | Modo público, provedores e se o envio de material está ligado |
| `POST /api/contribuicoes` | Envia material para análise (vira um Pull Request no repositório privado) |

Erros sempre vêm no formato `{"detail": "texto"}`.

## Publicar na internet (cada pessoa com a própria chave)

O sistema pode ficar num endereço aberto para qualquer pessoa. Nesse **modo público** cada visitante pode colar a
própria chave gratuita em **Configurações**. Se o servidor tiver uma chave (`GROQ_API_KEY` ou `GEMINI_API_KEY` com o
modelo), quem não colou a sua usa essa, dividida entre todos: o chat avisa que a cota pode acabar e, quando acaba,
pede a chave pessoal. Sem chave no servidor, o chat só funciona com a chave do visitante.

```mermaid
sequenceDiagram
    actor V as Visitante
    participant N as Navegador
    participant S as Servidor (modo público)
    participant L as Groq ou Gemini
    V->>N: cola a chave em Configurações
    N->>N: guarda a chave só neste navegador
    V->>N: faz uma pergunta
    N->>S: pergunta + chave (por HTTPS)
    S->>L: usa a chave só nesta chamada
    L-->>S: resposta
    S-->>N: resposta com fontes (a chave não fica guardada)
```

Como funciona o modo público (`MODO_PUBLICO=true`):

- **Chave:** vem do navegador a cada pergunta, é usada e descartada. Ela não é gravada nem aparece em mensagens de
  erro. Sem chave, o chat mostra onde adicioná-la; Simulado, Desempenho e Revisão funcionam sem chave.
- **Sem histórico:** o site público não guarda nada de ninguém. O Simulado funciona e corrige cada resposta na
  hora, mas as respostas não ficam salvas; Desempenho e Revisão aparecem só no uso local.
- **Limite de uso:** por IP, `LIMITE_PERGUNTAS_POR_MINUTO` (o site usa 10) e `LIMITE_ESCRITAS_POR_MINUTO` para criar
  simulados e responder (o site usa 30). O IP vem do proxy da hospedagem (`PROXIES_CONFIAVEIS=1`), não do que o
  navegador declara.

### Onde o site público roda

```mermaid
flowchart LR
    G["push na main<br/>(GitHub)"] --> A["GitHub Actions<br/>monta a imagem"]
    A --> R[("ECR + ghcr.io")]
    A -- "rag ingest<br/>(DATABASE_URL_INGESTAO)" --> B[("Postgres no Neon")]
    R --> L["AWS Lambda<br/>(modo público)"]
    L -- "só leitura<br/>(rag_publico)" --> B
    L --> V["🌐 visitantes"]
```

O site roda num **AWS Lambda** com a mesma imagem do compose, e o banco fica no [Neon](https://neon.tech) (Postgres
gerenciado, plano gratuito, com pgvector). O Lambda só cobra os segundos em que uma pergunta está sendo respondida,
então o custo fica em centavos por mês. Dois usuários acessam o banco: o dono do schema, que só o GitHub Actions usa
para ingerir o material, e o papel `rag_publico`, do site, que lê o material e não grava nada que fique.

1. **Banco no Neon.** Crie um projeto em [console.neon.tech](https://console.neon.tech) e, no *SQL Editor*, rode
   `CREATE EXTENSION IF NOT EXISTS vector;`. Copie a *connection string* do usuário dono (use o endpoint direto, sem
   `-pooler` no host) e guarde-a só em lugares seguros: não cole em chats, issues nem commits.
2. **Segredo de ingestão no GitHub.** Em *GitHub → repositório → Settings → Secrets and variables → Actions*, crie
   o segredo `DATABASE_URL_INGESTAO` com essa string. A cada push na `main`, depois de publicar a imagem, o workflow
   roda `rag ingest` no Neon (só os PDFs que mudaram são reprocessados).
3. **Papel do site.** Na sua máquina, com a senha numa variável de ambiente (nunca na linha de comando) e o
   `DATABASE_URL` apontando para o Neon com o usuário dono, rode `uv run rag criar-papel-publico --senha-env
   SENHA_PUBLICO`. Ele cria o papel `rag_publico`: `SELECT` no material e, no histórico, só escritas que o site
   desfaz em seguida.
4. **AWS.** Siga [deploy/aws/README.md](deploy/aws/README.md): repositório da imagem no ECR, acesso do GitHub por
   OIDC (sem chave guardada), a função com o `DATABASE_URL` do `rag_publico` e a Function URL, que é o endereço do
   site.

Bom saber:

- A primeira visita depois de um tempo parado leva uns 30–60 s: o Lambda carrega o modelo de embeddings e o Neon
  gratuito acorda o banco (o servidor reconecta sozinho). As seguintes respondem logo.
- O Lambda não grava nada em disco: as conversas do chat ficam no navegador de cada visitante.
- Alternativa sem AWS: um Space Docker do Hugging Face (`deploy/huggingface/`), que hoje exige o plano PRO. Com o
  segredo `HF_TOKEN` e a variável `HF_SPACE` no GitHub, o workflow também reinicia o Space a cada imagem nova.

## Contribuições de visitantes

### Trabalhos acadêmicos pelo Google Forms (o que o site usa)

Com `CONTRIBUICOES_FORMULARIO_URL` (o padrão já aponta para o formulário do projeto, `https://forms.gle/x6ZGam3rnUa81F3C9`),
a aba **Contribuir** mostra o guia para trabalhos acadêmicos (TCC, artigo, monografia...) e um botão que abre o
formulário. Os arquivos vão para o Google Drive do dono. Para aprovar: baixe o trabalho, converta para PDF se precisar
(a ingestão lê PDF), coloque em `Documents/` e faça push; o workflow ingere no Neon sozinho. Só links `https://` são
aceitos; deixar a variável vazia volta ao fluxo abaixo.

### Envio pelo próprio site, com Pull Request

Na aba **Contribuir**, qualquer visitante pode enviar um PDF, TXT, Markdown ou uma anotação escrita na hora. Nada
entra direto na base: cada envio vira um **Pull Request** num repositório privado seu, e você decide no GitHub.

```mermaid
flowchart LR
    V["Visitante<br/>aba Contribuir"] -->|envio| S["Site"]
    S -->|abre um PR| P["Repositório privado<br/>de contribuições"]
    P -->|você faz merge| A["GitHub Actions<br/>reconstrói a imagem"]
    P -.->|você fecha| X["Recusado:<br/>não entra"]
    A -->|reindexa e reinicia| S
```

- **Merge** = aprovado: na próxima atualização o material aparece nas respostas com o crédito (título e autor ou
  fonte). **Close** = recusado.
- O servidor não guarda nada do envio, nem IP: o arquivo vai direto para o PR.
- O que você aprova passa a ser público: vai na imagem Docker e nas respostas do chat.
- Até 3 envios por hora por IP, arquivos de até 4 MB, anotações de até 20 000 caracteres.
- Sem a configuração abaixo, a aba Contribuir mostra só o guia, sem o formulário.

### Preparação (uma vez)

1. **Crie um repositório privado** no GitHub (por exemplo `contribuicoes-rag`). Copie para ele o
   `deploy/contribuicoes/README.md` e, em `.github/workflows/`, o `deploy/contribuicoes/disparar-build.yml`.
2. **Crie três tokens finos** em *GitHub → Settings → Developer settings → Fine-grained tokens*, cada um com acesso
   a um único repositório e só às permissões abaixo:

   | Token | Repositório | Permissões | Onde guardar |
   |---|---|---|---|
   | Envio (o site abre o PR) | o privado | *Contents* e *Pull requests*: leitura e escrita | Space: segredo `CONTRIBUICOES_TOKEN` |
   | Leitura (o build baixa o aprovado) | o privado | *Contents*: só leitura | Este repositório: segredo `CONTRIBUICOES_TOKEN_LEITURA` |
   | Disparo (o merge avisa o build) | este (`RAG-Concurso-TI`) | *Actions*: leitura e escrita | Repositório privado: segredo `DISPARO_TOKEN` |

3. **No Space do Hugging Face** (*Settings → Variables and secrets*): variável `CONTRIBUICOES_REPO` com
   `seu-usuario/contribuicoes-rag` e o segredo `CONTRIBUICOES_TOKEN`.
4. **Neste repositório** (*Settings → Secrets and variables → Actions*): variável `CONTRIBUICOES_REPO` (o mesmo
   valor), segredo `CONTRIBUICOES_TOKEN_LEITURA` e, para o Space reiniciar sozinho, o segredo `HF_TOKEN` (token do
   Hugging Face com permissão de escrita no Space) e a variável `HF_SPACE` (`seu-usuario/nome-do-space`).

### Revisar e aprovar

1. Abra o PR no repositório privado. A descrição traz título, autor, link, licença e o começo do texto.
2. Confira a lista do PR: é útil, pode ser publicado, não tem dados pessoais. Se quiser, edite o `meta.yaml` ou o
   conteúdo no próprio PR.
3. **Merge** para aprovar ou **Close** para recusar. Para tirar algo que já entrou, apague a pasta dela na `main`.

Para testar localmente, aponte `CONTRIBUICOES_DIR` para uma pasta com contribuições (`<id>/meta.yaml` +
`conteudo.md`) e rode `rag ingest`.

## Para quem vai mexer no código

### Testes

```bash
uv run pytest                          # testes rápidos (LLM e embeddings falsos); precisam do Docker aberto
uv run pytest -m "slow or not slow"    # inclui a leitura de todos os PDFs e a conferência do ranking
cd web && npm test                     # testes da interface (Vitest + Testing Library)
```

### Front-end com recarga automática

Com o `rag servir` rodando em outro terminal:

```bash
cd web && npm run dev      # as chamadas /api vão para 127.0.0.1:8000
```

### Onde fica cada coisa

```
src/rag_concursos/
  pdf_text.py               lê e limpa as páginas dos PDFs
  material/                 entende as 7 seções, divide em trechos, extrai questões inéditas
  ingest.py                 preparação do material (só reprocessa o que mudou)
  index/                    embeddings, índice de vetores, BM25 e busca híbrida
  llm/client.py             conversa com o Gemini/Groq, com troca automática
  answer.py                 monta o pedido ao LLM, confere citações, usa o cache
  provas/                   importação das provas reais e gabaritos
  classificacao.py          tema de cada questão de prova
  avaliacao.py              avaliação com/sem RAG
  estudo/                   simulados, revisão e desempenho
  storage/                  Postgres (schemas material e estudo) e a migração do SQLite antigo
  api/                      API local (FastAPI), também entrega a interface web
  contribuicoes/            envio de material (vira PR) e leitura do que foi aprovado
  cli.py                    todos os comandos "rag ..."
provas.yaml                 configuração das provas reais
Dockerfile                  imagem pronta para rodar (docker-compose.yml sobe ela e o Postgres com o .env)
docker/iniciar.sh           entrada do container: ingere (se INGERIR_AO_INICIAR=true) e sobe o servidor
deploy/aws/                 passo a passo e políticas do site público no AWS Lambda
deploy/huggingface/         arquivos do Space do Hugging Face (alternativa, plano PRO)
deploy/contribuicoes/       arquivos para o repositório privado de contribuições
contribuicoes-aprovadas/    vazia no git; o build copia para cá o que foi aprovado
.github/workflows/          imagem no GHCR e no ECR, ingestão no Neon e atualização do Lambda
web/                        interface web (React + Vite + TypeScript)
docs/                       explicação didática, avaliação, planos de implementação
```

## Privacidade

- `ProvasEGabaritos/` não é versionado: os PDFs têm marca d'água com dados de quem baixou.
- O `.env` com as chaves de API e a senha do banco não é versionado. As strings de conexão do Neon ficam só nos
  segredos do GitHub (`DATABASE_URL_INGESTAO`) e nas variáveis da função Lambda (`DATABASE_URL`); a senha nunca
  aparece em logs nem em mensagens de erro.
- O material em `Documents/` é de autoria do mantenedor e é publicado junto com o projeto.
