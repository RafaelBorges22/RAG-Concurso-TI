# Plano 4: interface web (React)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Uma SPA em React, responsiva e servida pelo próprio `rag servir`, com as quatro telas do spec (Perguntar, Simulado, Desempenho, Revisão de erros) consumindo a API do Plano 3, sem mudar o contrato dela.

**Architecture:** O front-end fica em `web/`, na raiz do repositório: um projeto Vite + React + TypeScript com `package.json` próprio. `npm run build` gera `web/dist/`, que não é versionado (o Dockerfile do Plano 6 compila no próprio build). O `create_app` serve `web/dist/assets/` em `/assets` e responde a qualquer outro `GET` fora de `/api` com o `index.html` (fallback de SPA para o `BrowserRouter`). Sem build, a raiz responde 503 explicando como compilar. Em desenvolvimento, `npm run dev` usa o proxy do Vite para `/api` → `127.0.0.1:8000`. Todo acesso HTTP passa por `web/src/api.ts`, a costura que o modo demo (Plano 6) troca por `localStorage`. A lógica sem tela fica em módulos puros, e as telas são testadas com Testing Library usando um `api` simulado.

**Tech Stack:** React 19, TypeScript (strict), Vite, React Router (`BrowserRouter`), Vitest + @testing-library/react + jsdom, CSS puro (um arquivo global e classes simples). No back-end: Python 3.12, FastAPI `StaticFiles`/`FileResponse`. Node ≥ 20 (a máquina tem o 24) só para build e testes do front.

**Spec:** `docs/superpowers/specs/2026-12-16-rag-concursos-design.md` (§3.2, §3.4, §8.9, §8.10, §9 fase 9, §12 "framework do front-end"). Contrato da API: `src/rag_concursos/api/schemas.py`.

## Global Constraints

- SPA servida pelo próprio FastAPI, um único processo e container (spec §8.9). Rotas da API continuam sob `/api` e **não mudam**.
- Telas: Perguntar, Simulado (configurar → responder → resultado com explicações), Desempenho (por tema/banca, sugestão de foco), Revisão de erros (spec §8.9).
- Selos visíveis de origem (`prova`, `material`, `ia`) e de status. `preliminar` aparece como "gabarito preliminar" (spec §3.2, §8.9).
- Responsiva: usável a 360 px de largura. Sem app mobile (spec §6).
- Dependências de runtime do front: só `react`, `react-dom` e `react-router`. Sem biblioteca de UI, de estado ou de requisições, e nada de CDN ou fontes externas: a página funciona offline. Dependências de desenvolvimento: Vite, `@vitejs/plugin-react`, TypeScript, Vitest, jsdom e `@testing-library/{react,user-event,jest-dom}`.
- **Proibido `dangerouslySetInnerHTML`.** Texto da API entra só como filho de JSX, que o React escapa.
- Todo acesso HTTP passa por `web/src/api.ts` (costura do modo demo, spec §8.10). Componentes nunca chamam `fetch`.
- Tipos em `web/src/tipos.ts` espelham `schemas.py` campo a campo (mesmos nomes, `null` onde lá é `None`).
- Interface em português do Brasil.
- `.gitignore` ganha `web/node_modules/` e `web/dist/`. O `web/package-lock.json` é versionado.
- O usuário faz os próprios commits. Os passos "Commit" significam deixar os arquivos prontos e sugerir a mensagem; **não** rodar `git commit` nem `git add`.
- Fins de linha: `README.md`, `cli.py` e `config.py` são CRLF; `api/app.py`, `.gitignore` e os testes Python são LF. Confira com `git ls-files --eol <arquivo>` antes de editar e preserve. Arquivos novos em LF.
- Comandos Python rodam a partir de `C:\Dev\RAG` com `py -m uv run ...`. Comandos do front rodam em `C:\Dev\RAG\web` com `npm ...`.

## Review Focus

1. **Recarregar, voltar ou abrir direto um link profundo** (`/simulado/12`, `/desempenho`): o servidor devolve o `index.html` e a tela se reconstrói só a partir da API, abrindo o simulado na primeira questão pendente e com as já respondidas exibindo o resultado. Testes do fallback (Task 1) e de `indiceInicial` e da tela (Task 3).
2. **Clique duplo ou reenvio ao responder:** as alternativas ficam desabilitadas enquanto a requisição está pendente. Um 409 recarrega o simulado em vez de mostrar uma resposta errada. Teste de componente na Task 3.
3. **Erros da API** (503 sem índice/LLM, 502, 422 com `detail`, rede fora do ar): a mensagem do `detail` aparece, o formulário volta a ficar utilizável e nada fica "carregando" para sempre. Testes de `api.ts` (Task 1) e das telas (Tasks 2 e 3).
4. **`/api/...` inexistente e arquivos de `/assets` inexistentes** não podem cair no fallback e virar `index.html` com status 200. Devem dar 404 (JSON no caso da API). Testes na Task 1.
5. **Estados vazios e degradados:** simulado com `indisponiveis`; questão cujo `gabarito` voltou `null`; desempenho sem respostas; revisão vazia; filtros sem questões; pergunta com `recusou` ou `sem_citacao`; interface não compilada. Cada um mostra um aviso claro, não uma tela em branco. Testes nas Tasks 1 a 4.

---

## Arquivos

```
web/
  package.json, package-lock.json, tsconfig.json, vite.config.ts, index.html
  src/
    main.tsx          # createRoot + BrowserRouter
    App.tsx           # layout (nav) + <Routes>
    api.ts            # único módulo com fetch; ApiError
    tipos.ts          # espelho de schemas.py
    formato.ts        # funções puras de formatação
    simuladoEstado.ts # funções puras do simulado
    usarCarga.ts      # hook de carregamento {dados, erro, carregando, recarregar}
    componentes/      # Selos.tsx, Erro.tsx, Carregando.tsx, Questao.tsx
    paginas/          # Perguntar.tsx, ConfigurarSimulado.tsx, Simulado.tsx, Desempenho.tsx, Revisao.tsx
    estilo.css
    teste/setup.ts    # jest-dom
  src/**/*.test.ts(x)
src/rag_concursos/api/app.py   # Modify: estáticos + fallback
src/rag_concursos/config.py    # Modify: web_dir
src/rag_concursos/cli.py       # Modify: servir imprime URL / avisa sem build
tests/test_web.py              # Create
README.md, .gitignore          # Modify
```

---

### Task 1: projeto React, cliente da API e o FastAPI servindo o build

**Files:**
- Create: o projeto `web/` (a partir de `npm create vite@latest web -- --template react-ts`, enxugado: tire o conteúdo de exemplo, os assets e o ESLint do template), `web/src/{main.tsx,App.tsx,api.ts,tipos.ts,usarCarga.ts,estilo.css}`, `web/src/componentes/{Erro,Carregando}.tsx`, `web/src/paginas/*.tsx` (placeholders com o `<h1>` de cada tela), `web/src/teste/setup.ts`
- Modify: `src/rag_concursos/config.py`, `src/rag_concursos/api/app.py`, `.gitignore`
- Test: `tests/test_web.py`, `web/src/api.test.ts`, `web/src/App.test.tsx`

**Interfaces:**
- Produces (Python): `Settings.web_dir: Path = Path("web/dist")`. `create_app` monta `/assets` → `web_dir/assets` (`StaticFiles(check_dir=False)`) e registra por último `GET /{caminho:path}` (`include_in_schema=False`). Esse handler responde 404 JSON `{"detail": "Rota não encontrada."}` se `caminho` começar com `api/` ou for `api`, devolve `FileResponse(web_dir/"index.html")` se ele existir, e caso contrário responde 503 `text/plain` com "Interface web não compilada. Rode `npm install` e `npm run build` em web/."
- Produces (TS):
  - `tipos.ts`: `Filtros`, `TemaFiltro`, `NovoSimulado`, `QuestaoPublica`, `Trecho`, `Resultado`, `QuestaoDoSimulado`, `Simulado`, `QuestaoEmRevisao`, `Revisao`, `LinhaTema`, `LinhaBanca`, `LinhaSimulado`, `ItemFoco`, `Desempenho`, `Citacao`, `RespostaPergunta`, iguais a `schemas.py`.
  - `api.ts`: `class ApiError extends Error { status: number; detail: string }`; `chamar<T>(metodo, caminho, corpo?) => Promise<T>` (falha de rede → `status 0`, `detail "Sem conexão com o servidor."`; resposta sem `detail` JSON → `detail "Erro <status>."`). Exporta o objeto `api` com `filtros()`, `criarSimulado(c: NovoSimulado)`, `verSimulado(id)`, `responder({questao_id, alternativa, simulado_id})`, `desempenho()`, `revisao()` e `perguntar({pergunta, doc_ids?, secoes?})`. Os componentes importam `api` e os testes usam `vi.spyOn(api, ...)`.
  - `usarCarga<T>(carregar: () => Promise<T>, deps) => {dados: T|null, erro: ApiError|null, carregando: boolean, recarregar(): void}`. Ignora respostas que chegam depois do desmonte ou de uma troca de `deps`.
  - Rotas em `App.tsx`: `/` e `/perguntar` → Perguntar; `/simulado` → ConfigurarSimulado; `/simulado/:id` → Simulado; `/desempenho`; `/revisao`; `*` → `<Navigate to="/" replace />`. Nav com `NavLink` (classe ativa e `aria-current`).
  - `vite.config.ts`: `server.proxy["/api"] = "http://127.0.0.1:8000"`, `test: {environment: "jsdom", setupFiles: "src/teste/setup.ts"}`. Scripts: `dev`, `build` (`tsc -b && vite build`), `test` (`vitest run`).

- [ ] **Step 1: Testes Python que falham** em `tests/test_web.py`. Reaproveite `_semear`/`settings` de `test_api.py` (mova-os para o `conftest.py` sem mudar o comportamento) e crie um `web_dir` falso em `tmp_path` com `index.html` (`<div id="root">`) e `assets/app.js`:
  - `test_raiz_e_rotas_da_spa_devolvem_index`: `GET /`, `/simulado/12` e `/desempenho` → 200, `text/html`, corpo com `id="root"`.
  - `test_assets_servidos`: `GET /assets/app.js` → 200 com `javascript` no content-type.
  - `test_asset_inexistente_404`: `GET /assets/nao.js` → 404.
  - `test_api_desconhecida_json_404`: `GET /api/nao-existe` e `POST /api/nao-existe` → 404 com `{"detail": ...}`.
  - `test_api_inalterada`: `GET /api/filtros` → 200.
  - `test_sem_build_503`: com `web_dir` inexistente, `GET /` → 503 com "npm run build" no corpo, e `GET /api/filtros` continua 200.
- [ ] **Step 2: Rodar e ver falhar.** `py -m uv run pytest tests/test_web.py -v` → FAIL.
- [ ] **Step 3: Implementar o lado Python** (`config.py` CRLF, `app.py` LF, `.gitignore`).
- [ ] **Step 4: Rodar e ver passar.** `py -m uv run pytest -v` → tudo PASS.
- [ ] **Step 5: Criar o projeto `web/` e os testes TS que falham.**
  - `api.test.ts` (com `globalThis.fetch` trocado por `vi.fn`): 200 devolve o JSON; POST envia `Content-Type: application/json` e o corpo serializado; 422 `{"detail":"quantidade: x"}` → `ApiError {status 422, detail "quantidade: x"}`; 500 sem JSON → `detail "Erro 500."`; `fetch` rejeitado → `status 0` e "Sem conexão com o servidor."; `api.responder` faz `POST /api/respostas`.
  - `App.test.tsx` (com `MemoryRouter`): `/desempenho` mostra o heading "Desempenho" e o link da nav com `aria-current="page"`; `/qualquer` cai em Perguntar.
- [ ] **Step 6: Rodar e ver falhar.** `npm test` → FAIL.
- [ ] **Step 7: Implementar `api.ts`, `tipos.ts`, `usarCarga.ts`, `App.tsx` e o layout base em `estilo.css`** (coluna central de até 48rem, nav que quebra linha em tela estreita, `.erro`, `.aviso`, `.selo`, área de toque ≥ 44 px). `index.html` com `lang="pt-BR"`, `meta viewport` e favicon SVG inline (`data:`), sem pasta `public/`.
- [ ] **Step 8: Verificar.** `npm test` → PASS. `npm run build` → gera `web/dist/index.html` e `web/dist/assets/*.js` sem erro de tipo. Com `rag servir` no ar, `curl -s http://127.0.0.1:8000/desempenho` devolve o HTML. `git status` não lista `web/node_modules` nem `web/dist`.
- [ ] **Step 9: Commit** (sugerir): `feat: projeto React servido pelo FastAPI, cliente da API e rotas`

---

### Task 2: formatação, componentes comuns e tela Perguntar

**Files:**
- Create: `web/src/formato.ts`, `web/src/componentes/Selos.tsx`
- Modify: `web/src/paginas/Perguntar.tsx`, `estilo.css`
- Test: `web/src/formato.test.ts`, `web/src/paginas/Perguntar.test.tsx`

**Interfaces:**
- Consumes: `api`, `ApiError`, `usarCarga`, `tipos` (Task 1).
- Produces (`formato.ts`, usado pelas Tasks 3 e 4):
  - `pct(taxa: number | null): string`: `0.756` → `"76%"`, `null` → `"—"`.
  - `dataCurta(iso: string): string`: `"2026-12-18T14:05:00..."` → `"18/12/2026 14:05"` (usa os componentes do ISO, sem conversão de fuso).
  - `selos(q: Pick<QuestaoPublica, "origem"|"status"|"banca"|"orgao"|"ano">): {texto: string; classe: string}[]`, na ordem origem, status (só quando não for `ok`), banca·órgão·ano. Origem: `prova` → "Prova real", `material` → "Material", `ia` → "Gerada por IA". Status: `preliminar` → "gabarito preliminar", `anulada` → "anulada", `incompleta` → "incompleta". Classes `selo-<origem>`, `selo-<status>`, `selo-info`. Partes nulas da banca são omitidas e, se todas forem nulas, não há selo.
  - `segmentarResposta(texto: string, citacoes: Citacao[]): ({tipo:"texto"; valor:string} | {tipo:"cit"; n:number; fonte:string})[]`: troca cada `[n]` existente em `citacoes` por um segmento `cit` e mantém como texto os `[n]` sem citação. Funciona com `[1][2]` e `[1, 2]`.
  - `progressoRevisao(acertos: number): string`: `1` → `"1 de 2 acertos seguidos"`.
  - `<Selos questao={...} />` renderiza `selos()`.

- [ ] **Step 1: Testes que falham.** `formato.test.ts` cobre todos os exemplos acima, mais `segmentarResposta("A [1] e B [3].", [{n:1, fonte:"DOC 01, p. 2", doc_id:1, tema:"x"}])` → `[texto "A ", cit 1, texto " e B [3]."]`. `Perguntar.test.tsx`, com `api` simulado:
  - (a) uma resposta com citação mostra o texto, um `<sup>` "1" e a lista "Fontes" com a fonte;
  - (b) `recusou: true` mostra o aviso e nenhuma lista de fontes;
  - (c) `sem_citacao: true` mostra "Resposta sem citação do material: confira antes de confiar.";
  - (d) `ApiError(503, "Nenhum provedor de LLM configurado.")` mostra esse texto e o botão volta a ficar habilitado;
  - (e) enquanto a promessa está pendente, o botão fica desabilitado com "Consultando o material…";
  - (f) uma resposta contendo `<b>x</b>` aparece literalmente: `getByText(/<b>x<\/b>/)` existe e não há elemento `b`.
- [ ] **Step 2: Rodar e ver falhar.** `npm test`.
- [ ] **Step 3: Implementar.** Perguntar: `textarea` obrigatória, `<select>` opcional de tema ("Todos os temas" + temas de `api.filtros()`; se `filtros()` falhar, o select some e o resto funciona), envio com Ctrl+Enter. Texto da resposta em `white-space: pre-wrap`. Cada `<sup>` é um link para `#fonte-<n>`.
- [ ] **Step 4: Rodar e ver passar.** `npm test` e `npm run build`.
- [ ] **Step 5: Commit** (sugerir): `feat: tela Perguntar com citações`

---

### Task 3: Simulado (configurar → responder → resultado)

**Files:**
- Create: `web/src/simuladoEstado.ts`, `web/src/componentes/Questao.tsx`
- Modify: `web/src/paginas/ConfigurarSimulado.tsx`, `web/src/paginas/Simulado.tsx`, `estilo.css`
- Test: `web/src/simuladoEstado.test.ts`, `web/src/paginas/Simulado.test.tsx`, `web/src/paginas/ConfigurarSimulado.test.tsx`

**Interfaces:**
- Consumes: `api`, `ApiError`, `usarCarga`, `formato`, `<Selos>` (Tasks 1 e 2).
- Produces (`simuladoEstado.ts`):
  - `indiceInicial(sim: Simulado): number`: índice da primeira questão com `resposta === null`. Devolve `sim.questoes.length` (que significa "mostrar resultado") se todas estiverem respondidas ou a lista estiver vazia.
  - `aplicarResultado(sim: Simulado, r: Resultado): Simulado`: cópia com a `resposta` da questão `r.questao_id` preenchida, sem alterar o original.
  - `resumo(sim: Simulado): {total; respondidas; acertos; taxa: number|null; faltaram; indisponiveis}`, com `faltaram = max(0, solicitadas - questoes.length)`.
  - `montarCorpo(form: {doc_ids: number[]; bancas: string[]; origens: string[]; quantidade: number|string; distribuicao_real: boolean; somente_revisao: boolean}): NovoSimulado`: omite listas vazias e converte `quantidade` para inteiro.
  - `<Questao questao resposta onResponder desabilitada />`: selos, tema, enunciado `pre-wrap` e alternativas como botões. Depois de respondida, marca a escolhida e a certa e mostra "Acertou"/"Errou", o gabarito, o comentário, os trechos (`<details>` com fonte e texto) e a revisão ("Entrou na revisão" / `progressoRevisao`). Com `gabarito === null`, mostra "Esta questão foi retirada do banco depois de respondida."

- [ ] **Step 1: Testes que falham.**
  - `simuladoEstado.test.ts`: `indiceInicial` com nenhuma, algumas e todas respondidas, e com lista vazia; `aplicarResultado` não muta a entrada; `resumo` com `solicitadas 10`, 7 questões, 2 indisponíveis, 3 respondidas e 2 acertos → `{total:7, respondidas:3, acertos:2, taxa:2/3, faltaram:3, indisponiveis:2}`; `resumo` sem respostas → `taxa: null`; `montarCorpo` com `doc_ids: []` não envia a chave e `quantidade: "15"` → `15`.
  - `Simulado.test.tsx` (`MemoryRouter` em `/simulado/7`, `api` simulado):
    - (a) um simulado com a 1ª questão respondida abre em "Questão 2 de 3";
    - (b) clicar duas vezes numa alternativa chama `api.responder` uma única vez, com as alternativas desabilitadas até a promessa resolver;
    - (c) um 409 em `responder` chama `api.verSimulado` de novo;
    - (d) outra `ApiError` mostra o `detail` e reabilita as alternativas;
    - (e) com todas respondidas, aparece o resultado "2 de 3" com a lista das questões;
    - (f) um 404 em `verSimulado` mostra "Simulado não encontrado" com um link para `/simulado`;
    - (g) `indisponiveis` e `faltaram` mostram os avisos ("Vieram 7 de 10 questões pedidas").
  - `ConfigurarSimulado.test.tsx`: temas com 0 questões aparecem desabilitados; enviar chama `criarSimulado` com o corpo de `montarCorpo` e navega para `/simulado/<id>`; um 422 "Nenhuma questão atende aos filtros." aparece no formulário.
- [ ] **Step 2: Rodar e ver falhar.** `npm test`.
- [ ] **Step 3: Implementar.** **Configurar:** a partir de `api.filtros()`, checkboxes de temas (nome, prioridade A/B/M e nº de questões), bancas e origens (rótulos de `formato`), quantidade (1–100, padrão 10), "Seguir a distribuição real das provas" e "Só questões em revisão", além de "N questões sem tema" quando `sem_tema > 0`. **Simulado:** sempre carrega por `verSimulado(id)`. Cabeçalho "Questão i de total" com barra de progresso, `<Questao>` e navegação Anterior/Próxima (as respondidas podem ser revistas). Avançar da última vai para o resultado. Teclado: as teclas A–E respondem e a seta para a direita avança. **Resultado:** acertos/total, `pct`, a lista de todas as questões (escolhida × gabarito, comentário em `<details>`) e os links "Novo simulado" e "Ver desempenho".
- [ ] **Step 4: Rodar e ver passar.** `npm test` e `npm run build`.
- [ ] **Step 5: Commit** (sugerir): `feat: simulado com resultado e explicações`

---

### Task 4: Desempenho e Revisão

**Files:**
- Modify: `web/src/paginas/Desempenho.tsx`, `web/src/paginas/Revisao.tsx`, `estilo.css`
- Test: `web/src/paginas/Desempenho.test.tsx`, `web/src/paginas/Revisao.test.tsx`

**Interfaces:**
- Consumes: `api`, `usarCarga`, `formato`, `<Selos>`, `montarCorpo` (Tasks 1 a 3).

- [ ] **Step 1: Testes que falham** (`api` simulado, `MemoryRouter`).
  - Desempenho:
    - (a) com `respondidas: 0`, mostra "Você ainda não respondeu nenhuma questão" com um link para `/simulado` e a lista de não praticados;
    - (b) com dados, mostra os totais com `pct`, as tabelas "Por tema" e "Por banca" e o histórico com `dataCurta` e um link para `/simulado/<id>`;
    - (c) "Treinar" num item de foco chama `criarSimulado({doc_ids:[doc_id], quantidade: 10})` e navega para o simulado criado.
  - Revisão:
    - (a) com a lista vazia, mostra "Nenhuma questão em revisão. Uma questão errada entra aqui e sai depois de 2 acertos seguidos.";
    - (b) com 3 questões, mostra os selos, o enunciado truncado em 200 caracteres e `progressoRevisao`;
    - (c) "Revisar agora" chama `criarSimulado({somente_revisao: true, quantidade: 3})` e navega.
- [ ] **Step 2: Rodar e ver falhar.** `npm test`.
- [ ] **Step 3: Implementar.** As barras de taxa são `div`s com `width: <taxa*100>%` (sem barra quando `taxa === null`). As tabelas ficam num contêiner com `overflow-x: auto` para telas estreitas. Em "Revisar agora", `quantidade = min(n, 100)`.
- [ ] **Step 4: Rodar e ver passar.** `npm test` e `npm run build`.
- [ ] **Step 5: Commit** (sugerir): `feat: telas de desempenho e revisão de erros`

---

### Task 5: `servir`, README e verificação no navegador

**Files:**
- Modify: `src/rag_concursos/cli.py` (CRLF), `README.md` (CRLF)
- Test: `tests/test_cli.py` (acréscimo)

- [ ] **Step 1: Testes que falham** (com `uvicorn.run` trocado por um falso via `monkeypatch` e `web_dir` em `tmp_path`, apontado pela variável de ambiente `WEB_DIR` com `monkeypatch.setenv`, já que `Settings` lê o ambiente):
  - `test_servir_mostra_url`: com `web_dir/index.html` presente, `rag servir --port 8123` imprime `Interface web: http://127.0.0.1:8123/`;
  - `test_servir_avisa_sem_build`: sem build, imprime um aviso com `npm run build` e mesmo assim sobe a API (o `run` falso é chamado).
- [ ] **Step 2: Rodar e ver falhar.** `py -m uv run pytest tests/test_cli.py -k servir -v`.
- [ ] **Step 3: Implementar e documentar.** No README, troque "A interface web que consome essa API é um plano posterior." por uma seção "Interface web": requisito Node ≥ 20; `cd web && npm install && npm run build` uma vez (e de novo após mudar o front); `uv run rag servir` e abrir a URL; desenvolvimento com `npm run dev` (proxy para a API em 8000) e testes com `npm test`. Atualize também o status (Planos 1 a 4 concluídos; próximas etapas: questões geradas por IA e demo online).
- [ ] **Step 4: Rodar tudo.** `py -m uv run pytest` → PASS; `npm test` → PASS; `npm run build` → OK.
- [ ] **Step 5: Verificar no navegador** com o banco real (`data/rag.db`), sem sujar o histórico do usuário: antes de subir o `rag servir`, copie `data/desempenho.db` (se existir) para o scratchpad. No fim, pare o servidor e restaure a cópia, ou apague o `desempenho.db` criado se antes não havia nenhum. Com Playwright, em 1280 px e em 360 px:
  1. Perguntar: uma pergunta coberta mostra texto, citações e fontes. Sem LLM configurado, aparece o 503 legível.
  2. Simulado de 3 questões: responder uma certa e uma errada, dar F5 em `/simulado/<id>` (abre na 3ª, as anteriores com resultado), clicar duas vezes rápido numa alternativa (uma única resposta registrada) e terminar no resultado.
  3. Filtros impossíveis → "Nenhuma questão atende aos filtros."
  4. Desempenho mostra a resposta errada em "Por tema", e o Histórico leva de volta ao simulado.
  5. Revisão lista a errada e "Revisar agora" abre um simulado com ela.
  6. Uma questão real com `<` ou `&` no enunciado aparece literalmente (`SELECT id FROM questoes WHERE enunciado LIKE '%<%' LIMIT 1`).
  7. Abrir `/revisao` direto pela barra de endereço funciona, e o console fica sem erros.
- [ ] **Step 6: Commit** (sugerir): `feat: interface web no rag servir e documentação`
