# Contribuições de visitantes: plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** visitantes enviam arquivos ou anotações pela aba "Contribuir"; cada envio vira um PR num repositório privado;
depois do merge, o material entra na base do LLM no próximo build.

**Architecture:** o servidor valida o envio e abre o PR pela API REST do GitHub (nada fica no disco). O build da
imagem faz checkout das contribuições aprovadas e a ingestão as lê com um leitor genérico, na mesma passagem que os
DOCs. A aba "Contribuir" junta o passo a passo e o formulário.

**Tech Stack:** Python 3.12, FastAPI (+ `python-multipart`), httpx, pypdf, PyYAML; React 19 + Vitest; GitHub Actions;
Hugging Face Spaces.

**Spec:** `docs/superpowers/specs/2026-12-18-contribuicoes-design.md`

## Global Constraints

- Nada entra na busca sem merge no repositório privado; o servidor nunca guarda envios em disco.
- `CONTRIBUICOES_TOKEN` nunca aparece em resposta HTTP, log ou exceção que volte ao navegador.
- Sem `CONTRIBUICOES_REPO` e `CONTRIBUICOES_TOKEN`, a funcionalidade fica desligada: `POST /api/contribuicoes` → 404,
  `GET /api/config` → `aceita_contribuicoes: false`. Uso local sem nada configurado continua idêntico.
- Tipos aceitos: `.pdf`, `.txt`, `.md`; arquivo até 10 MB (`10 * 1024 * 1024` bytes); anotação até 20 000 caracteres;
  3 envios por hora por IP (429).
- `doc_id` de contribuição ≥ `ID_CONTRIBUICAO_MIN = 1000`; DOCs continuam 1–99.
- Nenhum dado pessoal no PR: sem IP, sem `X-Usuario`; só o nome opcional que o visitante digitar.
- Texto de interface em português, linguagem simples; fins de linha: CRLF em `README.md`, `cli.py`, `config.py`,
  `answer.py`, `llm/client.py`; LF no resto.
- Commits: o dono faz (regra do projeto); ao fim de cada tarefa, deixar pronto e sugerir a mensagem.

## Review Focus

- PDF escaneado (sem texto) ou arquivo `.pdf` que não é PDF → 422 com explicação, nunca 500.
- Envio com arquivo **e** texto, ou com nenhum dos dois → 422.
- GitHub fora do ar ou token inválido → 502 genérico, sem o token no corpo.
- PR revertido no repositório privado (pasta some) → o próximo ingest remove a contribuição do índice.
- Título com `/`, `..` ou emoji → não vira caminho nem nome de branch (só o `id` numérico é usado).

---

### Task 1: ingestão e citação de contribuições

**Files:**
- Create: `src/rag_concursos/contribuicoes/__init__.py`, `src/rag_concursos/contribuicoes/leitor.py`
- Modify: `src/rag_concursos/material/models.py` (`ID_CONTRIBUICAO_MIN`, `format_fonte`),
  `src/rag_concursos/ingest.py`, `src/rag_concursos/storage/db.py` (`load_temas`),
  `src/rag_concursos/config.py` (CRLF), `src/rag_concursos/cli.py` (CRLF, comando `ingest`)
- Test: `tests/test_contribuicoes_leitor.py`, `tests/test_ingest.py`

**Interfaces:**
- Produces:
  - `ID_CONTRIBUICAO_MIN: int = 1000` em `material/models.py`
  - `ler_contribuicao(pasta: Path) -> tuple[DocMeta, list[Section]]` — levanta `ValueError` com mensagem clara se
    `meta.yaml` ou o conteúdo forem inválidos. `DocMeta(doc_id=id, tema=f"Contribuição: {titulo}", prioridade="M",
    questoes_levantamento=None, arquivo=f"contribuicoes/{id}")`; uma `Section(numero=1, nome=f"{titulo} ({autor_ou_fonte})")`;
    linhas de PDF com a página real; TXT/MD com `pagina=0`.
  - `CAMPOS_META = ("id", "tipo", "titulo", "autor_ou_fonte", "link", "licenca", "observacao", "enviado_por", "enviado_em", "declaracao_direitos")`
  - `ingest_documents(docs_dir, conn, embedder, index_dir, contribuicoes_dir: Path | None = None) -> IngestReport`
  - `Settings.contribuicoes_dir: Path | None = None`
  - `db.load_temas(conn)` passa a devolver só `doc_id < ID_CONTRIBUICAO_MIN`.

- [ ] **Step 1: testes que falham**

```python
# tests/test_contribuicoes_leitor.py
def test_le_anotacao_markdown(tmp_path):
    pasta = _contribuicao(tmp_path, id=1700000000123, tipo="anotacao", conteudo=("conteudo.md", "# GitOps\n\nTexto."))
    meta, secoes = ler_contribuicao(pasta)
    assert meta.doc_id == 1700000000123 and meta.tema == "Contribuição: GitOps na prática"
    assert secoes[0].nome == "GitOps na prática (Fulana)" and secoes[0].linhas[0].pagina == 0

def test_meta_sem_titulo_e_erro_claro(tmp_path): ...       # ValueError com "titulo"
def test_id_abaixo_de_1000_e_recusado(tmp_path): ...       # ValueError
def test_pdf_sem_texto_e_recusado(tmp_path): ...           # ValueError com "texto"

# tests/test_ingest.py
def test_ingest_inclui_contribuicoes_e_remove_as_revertidas(...):
    # 1ª passagem com DOC 01 + 1 contribuição → contribuição em load_chunks, citação via format_fonte
    # apagar a pasta da contribuição → 2ª passagem a remove; DOC 01 continua
def test_contribuicao_invalida_vira_erro_sem_derrubar_o_resto(...)
def test_load_temas_ignora_contribuicoes(...)

# format_fonte
assert format_fonte(1700000000123, "GitOps (Fulana)", 4, 4) == "GitOps (Fulana), p. 4"
assert format_fonte(1700000000123, "GitOps (Fulana)", 0, 0) == "GitOps (Fulana)"
assert format_fonte(8, "Teoria essencial", 12, 13) == "DOC 08, p. 12–13, Teoria essencial"   # inalterado
```

`_contribuicao(...)` é um helper do teste que escreve `meta.yaml` (com `titulo: "GitOps na prática"`,
`autor_ou_fonte: "Fulana"`, `declaracao_direitos: true`) e o arquivo de conteúdo. PDF de teste com texto: usar um dos
PDFs de `Documents/` via fixture `docs_dir` existente; PDF sem texto: gerar com `pypdf.PdfWriter().add_blank_page`.

- [ ] **Step 2:** `py -m uv run pytest tests/test_contribuicoes_leitor.py tests/test_ingest.py -q` → falham.
- [ ] **Step 3: implementar.** Leitor: `yaml.safe_load`; exatamente um `conteudo.*` com extensão aceita; PDF via
  `extract_pages` + `clean_page`, recusado se o texto total limpo tiver menos de 200 caracteres. Ingestão: depois do
  laço dos DOCs, laço sobre `sorted(contribuicoes_dir.iterdir())` com o mesmo fluxo (hash do arquivo de conteúdo +
  `meta.yaml`, `chunk_document`, `replace_document` sem questões); o `id` numérico do nome da pasta entra em `vistos`
  mesmo com erro de leitura. `cli.ingest` passa `s.contribuicoes_dir`.
- [ ] **Step 4:** testes passam; `py -m uv run pytest -q` inteiro passa.
- [ ] **Step 5:** sugerir commit `1. feat: ingestão das contribuições aprovadas com citação própria`.

### Task 2: validação do envio e abertura do PR

**Files:**
- Create: `src/rag_concursos/contribuicoes/envio.py`, `src/rag_concursos/contribuicoes/github.py`
- Modify: `pyproject.toml` + `uv.lock` (`httpx` como dependência direta; `python-multipart`)
- Test: `tests/test_contribuicoes_envio.py`, `tests/test_contribuicoes_github.py`

**Interfaces:**
- Consumes: `CAMPOS_META`, `ID_CONTRIBUICAO_MIN` (Task 1)
- Produces:
  - `@dataclass(frozen=True) class Envio: id: int; tipo: Literal["arquivo","anotacao"]; titulo: str; autor_ou_fonte: str; link: str; licenca: str; observacao: str; enviado_por: str; enviado_em: str; nome_conteudo: str; conteudo: bytes; texto_extraido: str`
  - `class EnvioInvalido(ValueError)`
  - `montar_envio(*, titulo, autor_ou_fonte, link, licenca, observacao, enviado_por, declaracao_direitos: bool, texto: str | None, nome_arquivo: str | None, arquivo: bytes | None, agora: datetime) -> Envio` — valida tudo da seção "Envio (servidor)" do spec; `id = int(agora.timestamp() * 1000)`.
  - `meta_yaml(envio: Envio) -> str`, `corpo_do_pr(envio: Envio) -> str` (metadados + até 3000 caracteres de `texto_extraido` + lista de conferência)
  - `class FalhaGitHub(Exception)` — mensagem nunca contém o token
  - `abrir_pr(envio: Envio, repo: str, token: str, http: httpx.Client) -> int` (número do PR): `GET /repos/{repo}` (branch padrão) → `GET git/ref/heads/<padrão>` → `POST git/refs` (`contribuicao/<id>`) → `PUT contents/contribuicoes/<id>/meta.yaml` e `.../<nome_conteudo>` (base64) → `POST pulls` com título `Contribuição: <titulo>`.

- [ ] **Step 1: testes que falham** — `montar_envio`: anotação OK; arquivo e texto juntos → `EnvioInvalido`; nenhum →
  `EnvioInvalido`; `.exe` → `EnvioInvalido`; 10 MB + 1 byte → `EnvioInvalido`; anotação com 20 001 caracteres →
  `EnvioInvalido`; sem declaração → `EnvioInvalido`; `.pdf` com bytes `b"nao e pdf"` → `EnvioInvalido` (não exceção
  do pypdf); título `"../../x 🚀"` → `meta_yaml` o preserva como texto e nenhum caminho o usa. `abrir_pr` com
  `httpx.MockTransport`: sequência e caminhos das chamadas, cabeçalho `Authorization: Bearer <token>`, número
  devolvido; resposta 401 do GitHub → `FalhaGitHub` cujo `str()` não contém o token.
- [ ] **Step 2:** rodar → falham.
- [ ] **Step 3:** implementar; `py -m uv add httpx python-multipart`.
- [ ] **Step 4:** testes passam.
- [ ] **Step 5:** sugerir commit `1. feat: validação dos envios e abertura do PR no GitHub`.

### Task 3: rota da API e configuração

**Files:**
- Modify: `src/rag_concursos/config.py` (CRLF), `src/rag_concursos/api/app.py`, `src/rag_concursos/api/schemas.py`
- Test: `tests/test_api.py`

**Interfaces:**
- Consumes: `montar_envio`, `EnvioInvalido`, `abrir_pr`, `FalhaGitHub` (Task 2)
- Produces:
  - `Settings.contribuicoes_repo: str | None = None`, `Settings.contribuicoes_token: str | None = None`
  - `create_app(..., publicar_contribuicao: Callable[[Envio], int] | None = None)` — padrão: `abrir_pr` com os
    settings e um `httpx.Client(timeout=30)`; testes injetam um falso.
  - `GET /api/config` ganha `aceita_contribuicoes: bool`; `schemas.Config` idem.
  - `POST /api/contribuicoes` (multipart: `titulo`, `autor_ou_fonte`, `link`, `licenca`, `observacao`, `enviado_por`,
    `declaracao_direitos`, `texto` | `arquivo`) → 201 `{"recebido": true}`; 422 `EnvioInvalido`; 429 acima de 3/h por
    IP; 502 `"Não foi possível registrar o envio agora. Tente de novo mais tarde."` em `FalhaGitHub`; 404 se desligado.
  - `_Limite` ganha `janela_s: float = 60` para servir aos dois limites.

- [ ] **Step 1: testes que falham:** desligado → 404 e `aceita_contribuicoes: false`; ligado → anotação chega ao
  publicador falso com os campos certos e sem IP; arquivo grande → 422; 4º envio na mesma hora → 429; publicador que
  levanta `FalhaGitHub("... gsk_TOKEN ...")` → 502 sem o token no texto.
- [ ] **Step 2–4:** rodar, implementar (arquivo lido com limite: ler no máximo 10 MB + 1 byte), passar a suíte inteira.
- [ ] **Step 5:** sugerir commit `1. feat: rota de envio de contribuições`.

### Task 4: aba "Contribuir"

**Files:**
- Create: `web/src/paginas/Contribuir.tsx`, `web/src/paginas/Contribuir.test.tsx`
- Modify: `web/src/api.ts` (+ teste), `web/src/tipos.ts`, `web/src/App.tsx`, `web/src/componentes/BarraLateral.tsx`,
  `web/src/componentes/Icones.tsx`, `web/src/estilo.css`

**Interfaces:**
- Consumes: `GET /api/config` (`aceita_contribuicoes`), `POST /api/contribuicoes` (Task 3)
- Produces: `api.contribuir(dados: FormData): Promise<{ recebido: boolean }>` (POST multipart sem `Content-Type`
  manual, com `X-Usuario` como as outras chamadas); rota `/contribuir`; item "Contribuir" na lateral, sempre visível.

- [ ] **Step 1: testes que falham:** a página mostra os 6 tópicos do guia do spec (títulos: "O que é bem-vindo",
  "O que não é aceito", "Formatos e limites", "Como enviar", "O que acontece depois", "Crédito e privacidade") e o
  diagrama (`role="img"` com `aria-label` descrevendo o fluxo); com `aceita_contribuicoes: false` o formulário dá lugar
  ao aviso "O envio de material não está disponível neste site."; com `true`, enviar anotação chama `api.contribuir`
  com os campos e mostra "Recebido! O material vai ser analisado antes de entrar na base."; botão desabilitado sem
  título, sem declaração ou sem conteúdo; erro 422 aparece com o `detail`.
- [ ] **Step 2–4:** rodar, implementar (diagrama em SVG inline nas cores do tema), `npm test` e `npm run build` passam.
- [ ] **Step 5:** sugerir commit `1. feat: aba Contribuir com passo a passo e envio de material`.

### Task 5: build, deploy e documentação

**Files:**
- Create: `contribuicoes-aprovadas/.gitkeep`, `deploy/contribuicoes/disparar-build.yml`, `deploy/contribuicoes/README.md`
- Modify: `Dockerfile`, `.gitignore`, `.github/workflows/imagem.yml`, `docker-compose.yml`, `README.md` (CRLF),
  `deploy/huggingface/README.md`

**Interfaces:**
- Consumes: `CONTRIBUICOES_DIR` (Task 1)
- Produces:
  - Dockerfile: `COPY contribuicoes-aprovadas/ contribuicoes-aprovadas/` antes do `rag ingest`, com
    `ENV CONTRIBUICOES_DIR=/app/contribuicoes-aprovadas`; `.gitignore` ignora o conteúdo da pasta, exceto `.gitkeep`.
  - `imagem.yml`: env do job `TOKEN_CONTRIB: ${{ secrets.CONTRIBUICOES_TOKEN_LEITURA }}`; passo condicional
    (`if: env.TOKEN_CONTRIB != ''`) com `actions/checkout` (mesmo SHA já fixado) de `${{ vars.CONTRIBUICOES_REPO }}`
    em `_contrib/` e cópia de `_contrib/contribuicoes/*` para `contribuicoes-aprovadas/`; passo final condicional
    (`HF_TOKEN` e `vars.HF_SPACE`) com `curl -fsS -X POST "https://huggingface.co/api/spaces/$HF_SPACE/restart?factory=true" -H "Authorization: Bearer $HF_TOKEN"`.
  - `deploy/contribuicoes/disparar-build.yml`: workflow para o repositório privado — em `push` na `main`, roda
    `gh workflow run imagem.yml -R RafaelBorges22/RAG-Concurso-TI` com o segredo `DISPARO_TOKEN`.
  - README: seção "Contribuições de visitantes" com o passo a passo do dono (criar repositório privado, os três tokens
    e onde guardar cada um, como revisar e aprovar), com diagrama Mermaid.

- [ ] **Step 1:** `docker compose build` local passa com a pasta vazia; `actionlint` (se disponível) ou revisão
  manual do YAML.
- [ ] **Step 2:** ingest local com `CONTRIBUICOES_DIR` apontando para uma contribuição de teste em pasta temporária:
  aparece em `rag buscar` com a citação nova.
- [ ] **Step 3:** sugerir commit `1. ci: build com contribuições aprovadas e atualização do Space 2. docs: como receber e aprovar contribuições`.
