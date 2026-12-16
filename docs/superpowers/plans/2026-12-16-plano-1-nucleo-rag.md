# Plano 1: Núcleo do RAG (ingestão, busca híbrida, perguntar com citações)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Um CLI `rag` que ingere os 25 PDFs de `Documents/`, indexa os trechos com busca híbrida (embeddings locais + BM25) e responde perguntas em português com citação `DOC NN, p. X, Seção`, usando um LLM gratuito via API.

**Architecture:** Pacote Python `rag_concursos` (layout `src/`). A ingestão limpa as páginas, segmenta pelas 7 seções nomeadas, gera trechos com metadados e extrai as questões inéditas para o SQLite. Os vetores ficam num arquivo NumPy (busca por força bruta, com ~2.000 trechos), e o BM25 é reconstruído em memória a partir do SQLite. A resposta passa por uma camada de LLM compatível com a API da OpenAI, com fallback entre provedores (Gemini → Groq).

**Tech Stack:** Python 3.12 (via `uv`), pypdf, numpy, rank-bm25, sentence-transformers (`intfloat/multilingual-e5-small`), openai (cliente compatível), pydantic-settings, typer, pytest, SQLite (stdlib).

**Spec:** `docs/superpowers/specs/2026-12-16-rag-concursos-design.md`

## Global Constraints

- Tudo dentro de `C:\Dev\RAG`. Comandos rodam a partir dessa pasta.
- Python **3.12** em ambiente virtual gerenciado por `uv`. Não usar o Python 3.14 do sistema para o projeto.
- Embeddings rodam **localmente na CPU**. Nenhum serviço pago.
- LLM somente via tier gratuito, por endpoints compatíveis com OpenAI: Gemini `https://generativelanguage.googleapis.com/v1beta/openai/` e Groq `https://api.groq.com/openai/v1`. Chaves e nomes de modelo só no `.env`, nunca no código ou no git.
- `.gitignore` deve conter `ProvasEGabaritos/`, `.env`, `data/`, `.venv/`, `__pycache__/`, `.pytest_cache/`. `Documents/` **é** versionado.
- As 7 seções, com estes nomes exatos e nesta ordem: `Mapa do tema`, `Teoria essencial`, `Tabelas de comparação`, `Pegadinhas de banca`, `Questões inéditas`, `Resumo de revisão`, `Checklist`.
- Linhas removidas de toda página: rodapé `Material de estudo. Confira leis, versões e normas na fonte oficial. Página N`, a linha `Concursos de TI: …`, a repetição do título `DOC NN. <Tema>` e qualquer linha que comece com `pcimarkpci`.
- Respostas em português, sempre com citação `[n]` dos trechos. Frase exata de recusa: `O material não cobre esta pergunta.`
- Toda mensagem de commit termina com a linha `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Testes que carregam o modelo real ou leem o corpus inteiro usam o marcador `slow` e ficam fora da execução padrão (`addopts = "-m 'not slow'"`).

## Review Focus

1. **Pergunta com acento, maiúsculas ou sigla** ("Diferença entre UNION e UNION ALL", "lgpd", "Normalização") precisa casar com o texto independentemente de acento e caixa. O teste fica na Task 7 (`test_bm25_ignora_acento_e_caixa`).
2. **Filtro que exclui todos os trechos** (ex.: `--doc 24 --secao "Questões inéditas"`) precisa devolver a recusa sem chamar o LLM e sem exceção. O teste fica na Task 10 (`test_sem_trechos_recusa_sem_chamar_llm`).
3. **Sem chave de API ou cota esgotada** em todos os provedores: o CLI mostra uma mensagem clara em português e sai com código 2, sem traceback. Testes na Task 9 (`test_fallback_todos_falham`, `test_build_llm_sem_config`) e na Task 10 (`test_cli_perguntar_sem_llm`).
4. **PDF editado e reingerido:** os trechos e vetores antigos daquele DOC precisam sumir, sem duplicatas nem citações velhas. O teste fica na Task 8 (`test_reingestao_substitui_trechos`).
5. **LLM cita `[7]` com só 5 trechos, ou não cita nada:** citações inválidas são ignoradas, e a resposta sem nenhuma citação válida sai marcada `sem_citacao=True`. Os testes ficam na Task 10.

---

## Estrutura de arquivos

```
C:\Dev\RAG\
  pyproject.toml  .gitignore  .env.example  README.md
  src/rag_concursos/
    __init__.py
    config.py              Settings (pydantic-settings)
    pdf_text.py            extração e limpeza de páginas
    material/
      __init__.py
      models.py            SECOES, DocMeta, Line, Section, Chunk, Question
      parser.py            cabeçalho + segmentação em seções com páginas
      chunker.py           seção → trechos
      questions.py         questões inéditas + gabarito comentado
    storage/
      __init__.py
      db.py                schema SQLite e acesso
    index/
      __init__.py
      embedder.py          Embedder (protocolo) e E5Embedder
      vector_store.py      VectorIndex (NumPy) save/load/search
      bm25.py              tokenize, BM25Index
      hybrid.py            rrf_fuse, HybridRetriever, build_retriever
    ingest.py              pipeline incremental por hash
    llm/
      __init__.py
      client.py            OpenAICompatClient, FallbackClient, build_llm
    answer.py              prompt, citações, cache, answer_question
    cli.py                 typer: ingest, buscar, perguntar
  tests/
    conftest.py            FakeEmbedder, FakeLLM, fixtures de caminhos
    test_config.py  test_pdf_text.py  test_parser.py  test_chunker.py
    test_questions.py  test_db.py  test_vector_store.py  test_bm25_hybrid.py
    test_ingest.py  test_llm_client.py  test_answer.py  test_cli.py
```

---

### Task 1: Fundação do projeto

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `.env.example`, `src/rag_concursos/__init__.py`, `src/rag_concursos/config.py`, `tests/conftest.py`, `tests/test_config.py`

**Interfaces:**
- Produces: `Settings` com campos `docs_dir: Path = Path("Documents")`, `data_dir: Path = Path("data")`, `embedding_model: str = "intfloat/multilingual-e5-small"`, `llm_providers: list[str] = ["gemini", "groq"]`, `gemini_api_key: str | None`, `gemini_model: str | None`, `groq_api_key: str | None`, `groq_model: str | None`, `top_k: int = 5`; propriedades `db_path -> data_dir / "rag.db"` e `index_dir -> data_dir / "index"`. Lê `.env` e variáveis de ambiente sem prefixo. `get_settings() -> Settings`.

- [ ] **Step 1: Instalar uv e Python 3.12**

Run: `py -m pip install --user uv` e depois `uv python install 3.12`
Expected: `uv python list --only-installed` mostra uma 3.12.x.

- [ ] **Step 2: Criar o projeto e o repositório**

Run, em `C:\Dev\RAG`: `git init`, `uv init --package --name rag-concursos --python 3.12`, `uv add pypdf numpy rank-bm25 sentence-transformers openai pydantic-settings typer`, `uv add --dev pytest`.
Depois, edite o `pyproject.toml`:
- script `rag = "rag_concursos.cli:app"`;
- `[tool.pytest.ini_options]` com `markers = ["slow: carrega o modelo real ou lê o corpus inteiro"]`, `addopts = "-m 'not slow'"` e `pythonpath = ["src"]`.

Escreva o `.gitignore` conforme as Global Constraints. O `.env.example` traz as chaves de `Settings` vazias, com comentários apontando onde criar a chave gratuita (Google AI Studio, console da Groq) e avisando para conferir os nomes de modelo gratuitos vigentes.

- [ ] **Step 3: Escrever o teste que falha**

```python
# tests/test_config.py
from pathlib import Path
from rag_concursos.config import Settings

def test_defaults():
    s = Settings(_env_file=None)
    assert s.docs_dir == Path("Documents")
    assert s.db_path == Path("data") / "rag.db"
    assert s.index_dir == Path("data") / "index"
    assert s.llm_providers == ["gemini", "groq"]
    assert s.top_k == 5

def test_env_override(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "algum-modelo")
    monkeypatch.setenv("TOP_K", "8")
    s = Settings(_env_file=None)
    assert s.groq_model == "algum-modelo" and s.top_k == 8
```

- [ ] **Step 4: Rodar e ver falhar**

Run: `uv run pytest tests/test_config.py -v`
Expected: FAIL com `ModuleNotFoundError: rag_concursos.config`

- [ ] **Step 5: Implementar `Settings` e `get_settings()` em `src/rag_concursos/config.py`**

- [ ] **Step 6: Rodar e ver passar**

Run: `uv run pytest -v`
Expected: 2 passed

- [ ] **Step 7: Commit**

```bash
git add -A && git commit -m "chore: estrutura do projeto, dependências e configuração"
```
Confira antes que `git status` não lista `ProvasEGabaritos/` nem `.env`.

---

### Task 2: Extração e limpeza de páginas

**Files:**
- Create: `src/rag_concursos/pdf_text.py`, `tests/test_pdf_text.py`

**Interfaces:**
- Produces: `extract_pages(path: Path) -> list[str]` (texto cru por página, via `pypdf.PdfReader`, `""` para página sem texto); `clean_page(text: str, doc_title: str | None = None) -> str` (remove as linhas das Global Constraints, faz `strip` nas pontas de cada linha e descarta linhas vazias consecutivas); `file_hash(path: Path) -> str` (sha256 hex dos bytes).

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/test_pdf_text.py
from rag_concursos.pdf_text import clean_page, extract_pages

PAGINA = """DOC 01. SQL e SGBDs
Material de estudo. Confira leis, versões e normas na fonte oficial. Página 16
5. Questões inéditas
pcimarkpci MjgwNDowN2YwOjY0ODA6NGFhYjo=:V2VkLCAwOSBEZWM=
Questão 1 (estilo FGV)"""

def test_remove_cabecalho_rodape_e_marca():
    out = clean_page(PAGINA, doc_title="DOC 01. SQL e SGBDs")
    assert out == "5. Questões inéditas\nQuestão 1 (estilo FGV)"

def test_remove_linha_concursos_de_ti():
    txt = "Concursos de TI: Desenvolvimento de Sistemas   |   Prioridade: A | Questões no levantamento: 21\nTexto"
    assert clean_page(txt) == "Texto"

def test_extrai_doc01_real(docs_dir):
    pages = extract_pages(docs_dir / "DOC 01 - SQL e SGBDs.pdf")
    assert len(pages) == 23
    assert pages[0].startswith("DOC 01. SQL e SGBDs")
```

`docs_dir` é uma fixture em `tests/conftest.py` que devolve `Path(__file__).parents[1] / "Documents"`.

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_pdf_text.py -v`
Expected: FAIL (`ImportError`)

- [ ] **Step 3: Implementar as três funções em `src/rag_concursos/pdf_text.py`**

Regex do rodapé: `^Material de estudo\. Confira leis, versões e normas na fonte oficial\. Página \d+$`.

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_pdf_text.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: extração e limpeza de páginas dos PDFs"
```

---

### Task 3: Parser do material (cabeçalho e seções)

**Files:**
- Create: `src/rag_concursos/material/__init__.py`, `material/models.py`, `material/parser.py`, `tests/test_parser.py`

**Interfaces:**
- Consumes: `extract_pages`, `clean_page` (Task 2).
- Produces, em `material/models.py`:
  - `SECOES: tuple[str, ...]` (os 7 nomes);
  - `@dataclass(frozen=True) DocMeta(doc_id: int, tema: str, prioridade: str, questoes_levantamento: int | None, arquivo: str)`, onde `prioridade` é só a letra `A|B|M`;
  - `@dataclass(frozen=True) Line(pagina: int, texto: str)`;
  - `@dataclass Section(numero: int, nome: str, linhas: list[Line])`, com `numero == 0` e `nome == "Introdução"` para o texto antes de `1. Mapa do tema`, se houver;
  - `@dataclass(frozen=True) Chunk(id: str, doc_id: int, tema: str, prioridade: str, secao: str, pagina_inicial: int, pagina_final: int, texto: str)`;
  - `@dataclass(frozen=True) Question(id: str, origem: str, doc_id: int | None, banca: str | None, orgao: str | None, ano: str | None, enunciado: str, alternativas: dict[str, str], gabarito: str | None, comentario: str | None, status: str, trechos_fonte: list[str])`.
- Produces, em `material/parser.py`:
  - `parse_header(first_page: str, arquivo: str) -> DocMeta`: linha 1 `^DOC (\d{2})\. (.+)$`, `Prioridade: ([ABM])`, `Questões no levantamento: (\d+)` (ausente ou "não se aplica" → `None`);
  - `split_sections(pages: list[str], doc_title: str) -> list[Section]`: páginas limpas, numeradas a partir de 1. Um título de seção só é reconhecido pela linha exata `^{n}\. {SECOES[n-1]}\s*$`, procurada **em ordem**, para que "1. FROM e JOIN" não seja tomado como seção;
  - `parse_document(path: Path) -> tuple[DocMeta, list[Section]]`.

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/test_parser.py
from rag_concursos.material.parser import parse_header, split_sections, parse_document
from rag_concursos.material.models import SECOES

def test_header_prioridade_com_texto_extra():
    p1 = ("DOC 24. Legislação específica do órgão\n"
          "Concursos de TI: Desenvolvimento de Sistemas | Prioridade: A (depende do edital) | "
          "Questões no levantamento: não se aplica (depende do edital)\n")
    m = parse_header(p1, "DOC 24.pdf")
    assert (m.doc_id, m.tema, m.prioridade, m.questoes_levantamento) == (24, "Legislação específica do órgão", "A", None)

def test_item_numerado_nao_vira_secao():
    pages = ["1. Mapa do tema\nintro\n2. Teoria essencial\n1. FROM e JOIN (monta o conjunto)\nx",
             "3. Tabelas de comparação\nt\n4. Pegadinhas de banca\np\n5. Questões inéditas\nq\n"
             "6. Resumo de revisão\nr\n7. Checklist\nc"]
    secs = split_sections(pages, "DOC 01. X")
    assert [s.nome for s in secs] == list(SECOES)
    assert "1. FROM e JOIN (monta o conjunto)" in [l.texto for l in secs[1].linhas]
    assert secs[2].linhas[0].pagina == 2

def test_todos_os_docs_tem_7_secoes(docs_dir):
    for pdf in sorted(docs_dir.glob("DOC *.pdf")):
        meta, secs = parse_document(pdf)
        assert [s.nome for s in secs if s.numero > 0] == list(SECOES), pdf.name
    assert meta.doc_id == 25
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_parser.py -v`
Expected: FAIL (`ImportError`)

- [ ] **Step 3: Implementar `models.py` e `parser.py`**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_parser.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: parser de cabeçalho e das 7 seções do material"
```

---

### Task 4: Chunker

**Files:**
- Create: `src/rag_concursos/material/chunker.py`, `tests/test_chunker.py`

**Interfaces:**
- Consumes: `DocMeta`, `Section`, `Chunk` (Task 3).
- Produces: `chunk_document(meta: DocMeta, sections: list[Section], max_chars: int = 1800) -> list[Chunk]`.

**Regras:**
- A seção `Questões inéditas` **não** gera trechos; ela vai para o banco de questões (Task 5).
- Na seção `Pegadinhas de banca`, a unidade é o item: uma linha que começa com `^\d+\. ` mais as linhas seguintes até o próximo item. Nas demais seções, a unidade é a linha.
- As unidades são empacotadas em ordem até `max_chars`, sem cortar uma unidade ao meio. Uma unidade maior que `max_chars` vira um trecho sozinha.
- Em `Mapa do tema` e `Teoria essencial`, o trecho seguinte começa repetindo a última unidade do anterior (sobreposição).
- `id = f"{doc_id:02d}-s{numero}-{n:03d}"`, com `n` contado a partir de 1 dentro da seção. `pagina_inicial` e `pagina_final` vêm das `Line` usadas. `texto` é composto por `"\n".join` das linhas.

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/test_chunker.py
from rag_concursos.material.models import DocMeta, Section, Line
from rag_concursos.material.chunker import chunk_document

META = DocMeta(1, "SQL e SGBDs", "A", 21, "DOC 01.pdf")

def L(p, t): return Line(p, t)

def test_pegadinha_nao_e_cortada_e_questoes_ficam_fora():
    item = "6. **COUNT(*) em LEFT JOIN**. O grupo sem par aparece com 1 em vez de 0."
    secs = [Section(4, "Pegadinhas de banca", [L(14, item), L(14, "continua a pegadinha 6"), L(15, "7. Outra.")]),
            Section(5, "Questões inéditas", [L(16, "Questão 1 (estilo FGV)")])]
    chunks = chunk_document(META, secs, max_chars=60)
    assert chunks[0].texto == item + "\ncontinua a pegadinha 6"
    assert chunks[0].id == "01-s4-001" and chunks[1].pagina_inicial == 15
    assert all(c.secao != "Questões inéditas" for c in chunks)

def test_sobreposicao_na_teoria():
    linhas = [L(3, "a" * 50), L(3, "b" * 50), L(4, "c" * 50)]
    chunks = chunk_document(META, [Section(2, "Teoria essencial", linhas)], max_chars=110)
    assert chunks[1].texto.startswith("b" * 50)
    assert (chunks[1].pagina_inicial, chunks[1].pagina_final) == (3, 4)

def test_metadados_propagados():
    c = chunk_document(META, [Section(7, "Checklist", [L(23, "x")])])[0]
    assert (c.doc_id, c.tema, c.prioridade, c.secao) == (1, "SQL e SGBDs", "A", "Checklist")
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_chunker.py -v`
Expected: FAIL (`ImportError`)

- [ ] **Step 3: Implementar `chunk_document`**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_chunker.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: divisão das seções em trechos com metadados"
```

---

### Task 5: Questões inéditas do material

**Files:**
- Create: `src/rag_concursos/material/questions.py`, `tests/test_questions.py`

**Interfaces:**
- Consumes: `DocMeta`, `Section`, `Question` (Task 3).
- Produces: `parse_material_questions(meta: DocMeta, section: Section) -> list[Question]`. Recebe a seção `Questões inéditas`, que contém o bloco de questões, a linha `Gabarito comentado` e o bloco de gabaritos.

**Regras:**
- Separar no `^Gabarito comentado$`.
- Questões: dividir em `^Questão (\d+) \(estilo ([^)]+)\)$`. As alternativas começam em `^\(([A-E])\) `, e as linhas seguintes que não abrem nova alternativa são concatenadas a ela com espaço. O enunciado é tudo o que vem antes de `(A)`.
- Gabaritos: dividir em `^Questão (\d+): gabarito ([A-E])\b`. O `comentario` é o texto até o próximo gabarito.
- Campos: `id = f"mat-{doc_id:02d}-{n:02d}"`, `origem = "material"`, `banca` = o estilo, `orgao = ano = None`, `trechos_fonte = []`.
- `status = "ok"` se houver as 5 alternativas A–E e um gabarito; caso contrário, `"incompleta"`.

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/test_questions.py
import pytest
from rag_concursos.material.models import DocMeta, Section, Line
from rag_concursos.material.parser import parse_document
from rag_concursos.material.questions import parse_material_questions

META = DocMeta(1, "SQL e SGBDs", "A", 21, "x.pdf")

def test_alternativa_multilinha_e_incompleta():
    txt = ["Questão 1 (estilo Vunesp)", "Enunciado", "(A) um", "(B) dois que", "continua", "(C) três", "(D) quatro", "(E) cinco",
           "Questão 2 (estilo FGV)", "Sem alternativas", "(A) só uma",
           "Gabarito comentado", "Questão 1: gabarito B", "(B) Correta. Porque sim.", "Questão 2: gabarito A", "(A) ok"]
    qs = parse_material_questions(META, Section(5, "Questões inéditas", [Line(16, t) for t in txt]))
    assert qs[0].alternativas["B"] == "dois que continua"
    assert (qs[0].gabarito, qs[0].banca, qs[0].status) == ("B", "Vunesp", "ok")
    assert "Porque sim." in qs[0].comentario
    assert qs[1].status == "incompleta"

def test_doc01_real(docs_dir):
    meta, secs = parse_document(docs_dir / "DOC 01 - SQL e SGBDs.pdf")
    qs = parse_material_questions(meta, next(s for s in secs if s.nome == "Questões inéditas"))
    assert len(qs) == 10 and qs[0].id == "mat-01-01"
    assert (qs[0].banca, qs[0].gabarito) == ("FGV", "C")
    assert qs[9].banca == "Quadrix"

@pytest.mark.slow
def test_corpus_tem_230_questoes_ok(docs_dir):
    total = []
    for pdf in sorted(docs_dir.glob("DOC *.pdf")):
        meta, secs = parse_document(pdf)
        total += parse_material_questions(meta, next(s for s in secs if s.nome == "Questões inéditas"))
    assert len(total) == 230
    assert [q.id for q in total if q.status != "ok"] == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_questions.py -v -m "slow or not slow"`
Expected: FAIL (`ImportError`)

- [ ] **Step 3: Implementar `parse_material_questions`**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_questions.py -v -m "slow or not slow"`
Expected: 3 passed. Se `test_corpus_tem_230_questoes_ok` listar ids incompletos, inspecione os PDFs correspondentes e ajuste o parser, não o teste.

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: extração das questões inéditas e gabarito comentado"
```

---

### Task 6: Armazenamento SQLite

**Files:**
- Create: `src/rag_concursos/storage/__init__.py`, `storage/db.py`, `tests/test_db.py`

**Interfaces:**
- Consumes: `DocMeta`, `Chunk`, `Question` (Task 3).
- Produces:
  - `connect(path: Path | str) -> sqlite3.Connection`: cria a pasta pai e o schema se faltar, `row_factory = sqlite3.Row`; `":memory:"` é aceito.
  - `get_doc_hashes(conn) -> dict[int, str]`
  - `replace_document(conn, meta: DocMeta, file_hash: str, chunks: list[Chunk], questions: list[Question]) -> list[str]`: numa transação, apaga os trechos e questões do `doc_id` e insere os novos. Retorna os ids de trechos apagados.
  - `delete_document(conn, doc_id: int) -> list[str]`
  - `load_chunks(conn) -> dict[str, Chunk]`
  - `load_questions(conn, origem: str | None = None) -> list[Question]`
  - `cache_get(conn, key: str) -> str | None`, `cache_put(conn, key: str, value: str) -> None`

Schema (tabelas, colunas): `documentos(doc_id PK, tema, prioridade, questoes_levantamento, arquivo, hash)`; `trechos(id PK, doc_id, tema, prioridade, secao, pagina_inicial, pagina_final, texto)`; `questoes(id PK, origem, doc_id, banca, orgao, ano, enunciado, alternativas JSON, gabarito, comentario, status, trechos_fonte JSON)`; `cache_respostas(chave PK, valor, criado_em)`.

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/test_db.py
from rag_concursos.storage import db
from rag_concursos.material.models import DocMeta, Chunk, Question

META = DocMeta(1, "SQL", "A", 21, "a.pdf")
def ck(i): return Chunk(f"01-s2-{i:03d}", 1, "SQL", "A", "Teoria essencial", 3, 3, f"t{i}")
Q = Question("mat-01-01", "material", 1, "FGV", None, None, "E?", {"A": "a", "B": "b"}, "A", "c", "ok", [])

def test_replace_document_substitui_e_retorna_antigos():
    conn = db.connect(":memory:")
    db.replace_document(conn, META, "h1", [ck(1), ck(2)], [Q])
    old = db.replace_document(conn, META, "h2", [ck(3)], [Q])
    assert sorted(old) == ["01-s2-001", "01-s2-002"]
    assert list(db.load_chunks(conn)) == ["01-s2-003"]
    assert db.get_doc_hashes(conn) == {1: "h2"}
    assert db.load_questions(conn, "material")[0].alternativas == {"A": "a", "B": "b"}

def test_cache():
    conn = db.connect(":memory:")
    assert db.cache_get(conn, "k") is None
    db.cache_put(conn, "k", "v")
    assert db.cache_get(conn, "k") == "v"
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_db.py -v`
Expected: FAIL (`ImportError`)

- [ ] **Step 3: Implementar `storage/db.py`**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_db.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: armazenamento SQLite de documentos, trechos, questões e cache"
```

---

### Task 7: Embeddings, índice vetorial, BM25 e busca híbrida

**Files:**
- Create: `src/rag_concursos/index/__init__.py`, `index/embedder.py`, `index/vector_store.py`, `index/bm25.py`, `index/hybrid.py`, `tests/test_vector_store.py`, `tests/test_bm25_hybrid.py`
- Modify: `tests/conftest.py` (adicionar `FakeEmbedder`)

**Interfaces:**
- Consumes: `Chunk` (Task 3); `load_chunks` (Task 6).
- Produces:
  - `class Embedder(Protocol)`: `nome: str`; `embed_passages(texts: list[str]) -> np.ndarray` (N×D float32, normalizado L2); `embed_query(text: str) -> np.ndarray` (D).
  - `E5Embedder(model_name: str)`: via `sentence_transformers.SentenceTransformer`, prefixos obrigatórios do E5, `"passage: "` e `"query: "`, `normalize_embeddings=True`, `batch_size=32`, `nome = model_name`. O modelo é carregado de forma preguiçosa, na primeira chamada.
  - `VectorIndex(ids: list[str], vectors: np.ndarray)`, com atributos públicos `ids` e `vectors`: `search(query: np.ndarray, k: int, allowed: set[str] | None = None) -> list[tuple[str, float]]` (similaridade por produto escalar); `without(ids: set[str]) -> VectorIndex`; `add(ids: list[str], vectors: np.ndarray) -> VectorIndex`; `save(dir: Path, modelo: str) -> None`, que grava `vectors.npy`, `ids.json` e `meta.json` (`{"modelo", "dim"}`); `@staticmethod load(dir: Path) -> tuple[VectorIndex, str] | None`.
  - `tokenize(text: str) -> list[str]`: minúsculas, remoção de acentos (NFKD), tokens `\w+` e remoção de uma lista curta de stopwords do português (inclui no mínimo `a, o, e, de, da, do, em, entre, para, por, com, um, uma, que, qual, os, as`).
  - `BM25Index(items: list[tuple[str, str]])`, com `search(query: str, k: int, allowed: set[str] | None = None) -> list[tuple[str, float]]`, via `rank_bm25.BM25Okapi`. Ignora resultados com score ≤ 0.
  - `rrf_fuse(rankings: list[list[str]], k_rrf: int = 60) -> list[tuple[str, float]]`
  - `@dataclass(frozen=True) Hit(chunk: Chunk, score: float)`
  - `HybridRetriever(chunks: dict[str, Chunk], vectors: VectorIndex, bm25: BM25Index, embedder: Embedder)`, com `search(pergunta: str, k: int = 5, doc_ids: list[int] | None = None, secoes: list[str] | None = None) -> list[Hit]`. Os filtros viram o conjunto `allowed`; se ele ficar vazio, retorna `[]`. Cada busca traz 20 candidatos, que são fundidos por RRF e cortados em `k`.
  - `build_retriever(conn, index_dir: Path, embedder: Embedder) -> HybridRetriever`. Sem índice salvo, levanta `RuntimeError("Índice não encontrado. Rode `rag ingest` primeiro.")`.

`FakeEmbedder` (conftest): `nome = "fake"`. Faz um saco-de-palavras com `tokenize` e hashing em 64 dimensões, normalizado. É determinístico e não baixa modelo.

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/test_vector_store.py
import numpy as np
from rag_concursos.index.vector_store import VectorIndex

def test_search_allowed_without_add_e_roundtrip(tmp_path):
    v = np.eye(3, dtype=np.float32)
    idx = VectorIndex(["a", "b", "c"], v)
    assert idx.search(v[1], 1)[0][0] == "b"
    assert idx.search(v[1], 1, allowed={"a", "c"})[0][0] in {"a", "c"}
    idx2 = idx.without({"b"}).add(["d"], v[1:2])
    idx2.save(tmp_path, "fake")
    loaded, modelo = VectorIndex.load(tmp_path)
    assert modelo == "fake" and loaded.search(v[1], 1)[0][0] == "d"
    assert VectorIndex.load(tmp_path / "nada") is None
```

```python
# tests/test_bm25_hybrid.py
from rag_concursos.index.bm25 import BM25Index, tokenize
from rag_concursos.index.hybrid import rrf_fuse

def test_bm25_ignora_acento_e_caixa():
    idx = BM25Index([("x", "Normalização e formas normais"), ("y", "UNION ALL mantém duplicatas"),
                     ("z", "LGPD e dados pessoais")])
    assert idx.search("normalizacao", 1)[0][0] == "x"
    assert idx.search("diferença entre union e Union All", 1)[0][0] == "y"
    assert idx.search("lgpd", 1)[0][0] == "z"
    assert idx.search("lgpd", 3, allowed={"x"}) == []

def test_tokenize_remove_stopwords():
    assert tokenize("A diferença entre UNION e UNION ALL") == ["diferenca", "union", "union", "all"]

def test_rrf_prefere_consenso():
    fused = rrf_fuse([["a", "b", "c"], ["b", "c", "a"]])
    assert fused[0][0] == "b"
```

Acrescentar em `tests/test_bm25_hybrid.py` um teste `test_hybrid_filtros(tmp_path)` que:
- monta 3 `Chunk` (DOC 01 "Teoria essencial", DOC 01 "Checklist", DOC 08 "Teoria essencial") com `FakeEmbedder`;
- verifica que `search("x", doc_ids=[8])` só retorna trechos do DOC 8;
- verifica que `search("x", doc_ids=[24])` retorna `[]`.

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_vector_store.py tests/test_bm25_hybrid.py -v`
Expected: FAIL (`ImportError`)

- [ ] **Step 3: Implementar os quatro módulos de `index/`**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_vector_store.py tests/test_bm25_hybrid.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: índice vetorial, BM25 e busca híbrida com RRF e filtros"
```

---

### Task 8: Ingestão incremental e CLI `ingest` / `buscar`

**Files:**
- Create: `src/rag_concursos/ingest.py`, `src/rag_concursos/cli.py`, `tests/test_ingest.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: Tasks 2–7.
- Produces:
  - `@dataclass IngestReport(processados: list[int], ignorados: list[int], removidos: list[int])`
  - `ingest_documents(docs_dir: Path, conn, embedder: Embedder, index_dir: Path) -> IngestReport`. O fluxo:
    1. Para cada `DOC *.pdf`, compara `file_hash` com `get_doc_hashes`. Se igual, ignora.
    2. Se mudou: `parse_document` → `chunk_document` + `parse_material_questions` → `replace_document`. Remove os ids antigos do índice e adiciona os vetores dos novos trechos.
    3. DOCs que estão no banco mas sumiram da pasta vão para `delete_document` e saem do índice.
    4. Se o `meta.json` tiver um modelo diferente de `embedder.nome`, todos os documentos são reprocessados.
    5. Salva o índice no fim.
  - `cli.py`: `app = typer.Typer()`, com os comandos:
    - `ingest`: imprime "Processados: N, ignorados: N, removidos: N, trechos: N, questões: N";
    - `buscar PERGUNTA [--doc INT]... [--secao TEXT]... [--k INT]`: imprime cada hit como `[n] DOC 01, p. 14, Pegadinhas de banca (score)` seguido das primeiras 300 letras.

    Ao iniciar, chama `sys.stdout.reconfigure(encoding="utf-8")`. Um `RuntimeError` vira uma mensagem em vermelho e `typer.Exit(2)`. O embedder usado é `E5Embedder(settings.embedding_model)`, exceto quando substituído nos testes via `cli.make_embedder` (função de módulo que os testes podem trocar com `monkeypatch`).

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/test_ingest.py
import shutil
from rag_concursos.ingest import ingest_documents
from rag_concursos.storage import db
from rag_concursos.index.vector_store import VectorIndex

def setup(tmp_path, docs_dir, nomes):
    d = tmp_path / "docs"; d.mkdir()
    for n in nomes: shutil.copy(docs_dir / n, d / n)
    return d

DOC01, DOC08 = "DOC 01 - SQL e SGBDs.pdf", "DOC 08 - Segurança da informação.pdf"

def test_segunda_ingestao_ignora(tmp_path, docs_dir, fake_embedder):
    d = setup(tmp_path, docs_dir, [DOC01]); conn = db.connect(":memory:")
    assert ingest_documents(d, conn, fake_embedder, tmp_path / "idx").processados == [1]
    assert ingest_documents(d, conn, fake_embedder, tmp_path / "idx").ignorados == [1]
    assert len(db.load_questions(conn, "material")) == 10

def test_reingestao_substitui_trechos(tmp_path, docs_dir, fake_embedder):
    d = setup(tmp_path, docs_dir, [DOC01, DOC08]); conn = db.connect(":memory:")
    ingest_documents(d, conn, fake_embedder, tmp_path / "idx")
    antes = len(db.load_chunks(conn))
    conn.execute("UPDATE documentos SET hash='velho' WHERE doc_id=1")  # simula edição
    rep = ingest_documents(d, conn, fake_embedder, tmp_path / "idx")
    idx, _ = VectorIndex.load(tmp_path / "idx")
    assert rep.processados == [1] and len(db.load_chunks(conn)) == antes
    assert sorted(idx.ids) == sorted(db.load_chunks(conn))

def test_doc_removido_da_pasta(tmp_path, docs_dir, fake_embedder):
    d = setup(tmp_path, docs_dir, [DOC01, DOC08]); conn = db.connect(":memory:")
    ingest_documents(d, conn, fake_embedder, tmp_path / "idx")
    (d / DOC08).unlink()
    assert ingest_documents(d, conn, fake_embedder, tmp_path / "idx").removidos == [8]
    assert {c.doc_id for c in db.load_chunks(conn).values()} == {1}
```

`tests/test_cli.py` usa `typer.testing.CliRunner`. Com `monkeypatch`, aponta `DOCS_DIR` (cópia só do DOC 01) e `DATA_DIR` para `tmp_path` e troca `cli.make_embedder` pelo `FakeEmbedder`. O teste `test_cli_ingest_e_buscar` verifica:
- `ingest` sai com código 0 e a saída contém "Processados: 1";
- `buscar "COUNT em LEFT JOIN" --doc 1` sai com código 0 e a saída contém "DOC 01, p.".

O teste `test_cli_buscar_sem_indice` verifica que `buscar` sem ingest prévio sai com código 2 e a saída contém "rag ingest".

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_ingest.py tests/test_cli.py -v`
Expected: FAIL (`ImportError`)

- [ ] **Step 3: Implementar `ingest_documents` e os comandos `ingest`/`buscar`**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest -v`
Expected: todos passam

- [ ] **Step 5: Ingestão real (verificação manual)**

Run: `uv run rag ingest`, depois `uv run rag buscar "diferença entre UNION e UNION ALL"` e `uv run rag buscar "ataque man-in-the-middle no Diffie-Hellman"`.
Expected:
- a primeira execução baixa o modelo e termina com "Processados: 25";
- a segunda execução termina com "ignorados: 25";
- a busca de UNION traz um hit do DOC 01 no top-3;
- a de Diffie-Hellman traz um hit do DOC 08 no top-3.

Anote os resultados para o README (Task 11).

- [ ] **Step 6: Commit**

```bash
git add -A && git commit -m "feat: ingestão incremental e comandos ingest e buscar"
```

---

### Task 9: Cliente de LLM com fallback

**Files:**
- Create: `src/rag_concursos/llm/__init__.py`, `llm/client.py`, `tests/test_llm_client.py`
- Modify: `tests/conftest.py` (adicionar `FakeLLM`)

**Interfaces:**
- Consumes: `Settings` (Task 1).
- Produces:
  - Exceções `LLMError(Exception)` e `LLMUnavailable(LLMError)`.
  - `class LLMClient(Protocol)`: `nome: str`; `complete(system: str, user: str) -> str`.
  - `BASE_URLS: dict[str, str]`, com as duas URLs das Global Constraints.
  - `OpenAICompatClient(nome: str, base_url: str, api_key: str, model: str, timeout: float = 60)`. Usa `openai.OpenAI(...).chat.completions.create(model, messages=[system, user], temperature=0.2)`. Converte `openai.APIError` e subclasses em `LLMError(f"{nome}: {detalhe}")`.
  - `FallbackClient(clients: list[LLMClient])`. `complete` tenta em ordem. Se todos falham, levanta `LLMUnavailable("Nenhum provedor de LLM respondeu: gemini: …; groq: …")`. `nome` é o nome do cliente que respondeu por último, ou o primeiro.
  - `build_llm(settings: Settings) -> FallbackClient`. Usa os provedores de `llm_providers` que tenham chave **e** modelo. Se nenhum tiver, levanta `LLMUnavailable("Nenhum provedor de LLM configurado. Defina GEMINI_API_KEY e GEMINI_MODEL (ou GROQ_API_KEY e GROQ_MODEL) no arquivo .env.")`.

`FakeLLM(respostas: list[str] | Exception, nome="fake")` (conftest): devolve as respostas em sequência ou levanta a exceção, e registra as chamadas em `.chamadas`.

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/test_llm_client.py
import pytest
from rag_concursos.config import Settings
from rag_concursos.llm.client import FallbackClient, LLMError, LLMUnavailable, build_llm

def test_fallback_usa_segundo(fake_llm_cls):
    a = fake_llm_cls(LLMError("gemini: 429"), nome="gemini"); b = fake_llm_cls(["ok"], nome="groq")
    c = FallbackClient([a, b])
    assert c.complete("s", "u") == "ok" and c.nome == "groq"

def test_fallback_todos_falham(fake_llm_cls):
    c = FallbackClient([fake_llm_cls(LLMError("gemini: 429"), nome="gemini"),
                        fake_llm_cls(LLMError("groq: 401"), nome="groq")])
    with pytest.raises(LLMUnavailable, match="gemini: 429.*groq: 401"):
        c.complete("s", "u")

def test_build_llm_sem_config():
    with pytest.raises(LLMUnavailable, match="GEMINI_API_KEY"):
        build_llm(Settings(_env_file=None))

def test_build_llm_so_provedor_completo():
    s = Settings(_env_file=None, groq_api_key="k", groq_model="m", gemini_api_key="k")  # gemini sem modelo
    assert [c.nome for c in build_llm(s).clients] == ["groq"]
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_llm_client.py -v`
Expected: FAIL (`ImportError`)

- [ ] **Step 3: Implementar `llm/client.py`**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/test_llm_client.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: cliente de LLM compatível com OpenAI e fallback entre provedores"
```

---

### Task 10: Responder com citações, cache e CLI `perguntar`

**Files:**
- Create: `src/rag_concursos/answer.py`, `tests/test_answer.py`
- Modify: `src/rag_concursos/cli.py`, `tests/test_cli.py`, `tests/conftest.py` (fixture `retriever_doc01`)

**Interfaces:**
- Consumes: `HybridRetriever`, `Hit` (Task 7); `cache_get`/`cache_put` (Task 6); `LLMClient`, `LLMUnavailable`, `build_llm` (Task 9).
- Produces:
  - `RECUSA = "O material não cobre esta pergunta."`
  - `SYSTEM_PROMPT` (texto exato abaixo).
  - `@dataclass Citation(n: int, doc_id: int, tema: str, secao: str, pagina_inicial: int, pagina_final: int)`, com `label() -> str`. Exemplos: `"DOC 08, p. 12, Teoria essencial"` e `"DOC 08, p. 12–13, Teoria essencial"`.
  - `@dataclass Answer(texto: str, citacoes: list[Citation], recusou: bool, sem_citacao: bool)`
  - `build_user_prompt(pergunta: str, hits: list[Hit]) -> str`, no formato `"Trechos:\n\n[1] (DOC 01, p. 14, Pegadinhas de banca)\n<texto>\n\n[2] …\n\nPergunta: <pergunta>"`.
  - `answer_question(pergunta: str, retriever: HybridRetriever, llm: LLMClient, conn, k: int = 5, doc_ids: list[int] | None = None, secoes: list[str] | None = None) -> Answer`. As regras:
    - Sem hits: devolve `Answer(RECUSA, [], True, False)` **sem chamar o LLM**.
    - Chave de cache: sha256 de (pergunta normalizada em minúsculas, sem acento e com espaços colapsados) + filtros + k. Em caso de acerto no cache, retorna o `Answer` salvo como JSON.
    - Referências `[n]` válidas (1..len(hits)) viram `citacoes`, sem repetição e em ordem de aparição; as inválidas são ignoradas.
    - `recusou = texto.strip().startswith(RECUSA)`; `sem_citacao = not recusou and not citacoes`.
    - `LLMUnavailable` propaga, e nesse caso nada é cacheado.
  - Comando `perguntar PERGUNTA [--doc INT]... [--secao TEXT]...`:
    - imprime a resposta e depois "Fontes:" com `[n] label`;
    - se `sem_citacao`, imprime o aviso "Atenção: a resposta não citou nenhum trecho; confira no material.";
    - `LLMUnavailable` vira mensagem em vermelho e `Exit(2)`;
    - o LLM vem de `cli.make_llm(settings)`, substituível nos testes.

SYSTEM_PROMPT (copiar exatamente):

```
Você é um assistente de estudo para concursos de TI. Responda em português, de forma clara e objetiva, usando SOMENTE as informações dos trechos fornecidos. Indique a fonte de cada afirmação com o número do trecho entre colchetes, por exemplo [1] ou [2][3]. Não use conhecimento externo. Se os trechos não forem suficientes para responder, responda exatamente: O material não cobre esta pergunta.
```

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/test_answer.py
from rag_concursos.answer import answer_question, RECUSA, build_user_prompt
from rag_concursos.storage import db

def test_citacoes_validas_e_invalidas(retriever_doc01, fake_llm_cls):
    llm = fake_llm_cls(["UNION ALL mantém duplicatas [1][7]. Já UNION remove [1]."])
    a = answer_question("union all", retriever_doc01, llm, db.connect(":memory:"))
    assert [c.n for c in a.citacoes] == [1] and not a.sem_citacao and not a.recusou
    assert a.citacoes[0].label().startswith("DOC 01, p. ")

def test_sem_citacao_marcada(retriever_doc01, fake_llm_cls):
    a = answer_question("union all", retriever_doc01, fake_llm_cls(["Resposta solta."]), db.connect(":memory:"))
    assert a.sem_citacao

def test_recusa_do_modelo(retriever_doc01, fake_llm_cls):
    a = answer_question("receita de bolo", retriever_doc01, fake_llm_cls([RECUSA]), db.connect(":memory:"))
    assert a.recusou and not a.sem_citacao

def test_sem_trechos_recusa_sem_chamar_llm(retriever_doc01, fake_llm_cls):
    llm = fake_llm_cls(["não deveria"])
    a = answer_question("x", retriever_doc01, llm, db.connect(":memory:"), doc_ids=[24])
    assert a.texto == RECUSA and llm.chamadas == []

def test_cache_evita_segunda_chamada(retriever_doc01, fake_llm_cls):
    conn = db.connect(":memory:"); llm = fake_llm_cls(["ok [1]", "outra"])
    answer_question("Union  ALL?", retriever_doc01, llm, conn)
    a = answer_question("union all?", retriever_doc01, llm, conn)
    assert a.texto == "ok [1]" and len(llm.chamadas) == 1

def test_prompt_rotula_trechos(retriever_doc01):
    hits = retriever_doc01.search("union", k=2)
    p = build_user_prompt("Pergunta?", hits)
    assert p.startswith("Trechos:\n\n[1] (DOC 01, p. ") and p.endswith("Pergunta: Pergunta?")
```

A fixture `retriever_doc01` (conftest) ingere uma cópia do DOC 01 com `FakeEmbedder` num `tmp_path` e devolve `build_retriever(...)`.

Em `tests/test_cli.py`, acrescente `test_cli_perguntar_sem_llm`: com `cli.make_llm` levantando `LLMUnavailable("Nenhum provedor de LLM configurado…")`, `perguntar "x"` sai com código 2 e a saída contém "Nenhum provedor".

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/test_answer.py tests/test_cli.py -v`
Expected: FAIL (`ImportError`)

- [ ] **Step 3: Implementar `answer.py` e o comando `perguntar`**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest -v`
Expected: todos passam

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: respostas com citações, recusa, cache e comando perguntar"
```

---

### Task 11: Verificação ponta a ponta e README

**Files:**
- Create/Modify: `README.md`

- [ ] **Step 1: Configurar uma chave real**

Copie `.env.example` para `.env` e preencha ao menos um provedor (chave + modelo gratuito vigente). Isso exige que o usuário crie a chave e informe o modelo.

- [ ] **Step 2: Rodar perguntas reais**

Run:
- `uv run rag perguntar "Qual a diferença entre UNION e UNION ALL?"`
- `uv run rag perguntar "O que é ataque man-in-the-middle no Diffie-Hellman?" --doc 8`
- `uv run rag perguntar "Qual a receita de pão de queijo?"`

Expected:
- as duas primeiras respondem em português, com "Fontes:" apontando DOC 01 e DOC 08;
- a terceira imprime `O material não cobre esta pergunta.`

- [ ] **Step 3: Rodar a suíte completa, incluindo os testes lentos**

Run: `uv run pytest -m "slow or not slow" -q`
Expected: todos passam

- [ ] **Step 4: Escrever o README**

Seções:
- o que é o projeto;
- arquitetura (o diagrama do §8.1 do spec);
- como instalar (uv, Python 3.12, `.env`);
- comandos `ingest`, `buscar` e `perguntar`, com exemplo de saída real do Step 2;
- privacidade: `ProvasEGabaritos/` e `.env` fora do git;
- próximos passos (planos 2–6).

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "docs: README do núcleo do RAG"
```

---

## Próximos planos (escritos após a conclusão deste)

O spec cobre subsistemas independentes. Cada um vira um plano próprio, que entrega software funcionando:

2. **Importação das provas reais e avaliação:** `provas.yaml`, parser de provas e gabaritos (os dois formatos, bloco do cargo, anuladas, preliminar, texto-base compartilhado, incompletas conservadoras), classificação de tema pelo LLM com o tema "Geral" quando houver baixa confiança, e relatório de avaliação in-sample com a ressalva no README, com e sem legislação.
3. **Simulados, desempenho e revisão:** FastAPI, tabelas `simulados`/`respostas`/`revisao`, distribuição real de temas, regra de 2 acertos seguidos e sugestão de foco por prioridade.
4. **Questões geradas por IA:** geração no estilo da banca com pegadinhas e exemplos, saída JSON e verificação independente com descarte.
5. **Interface web:** SPA servida pelo FastAPI, com as telas Perguntar, Simulado, Desempenho e Revisão.
6. **Modo demo e deploy:** `localStorage`, limite diário por IP, questões pré-geradas, Docker no Hugging Face Spaces e página no portfólio Astro.
