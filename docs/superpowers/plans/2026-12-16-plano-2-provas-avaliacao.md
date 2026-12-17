# Plano 2: importação das provas, classificação de tema e avaliação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Importar as 386 questões das 7 provas reais com gabarito oficial, classificá-las por tema (DOC) com o LLM e medir a qualidade do RAG (recuperação e acerto de questões), gerando um relatório para o README.

**Architecture:** Um `provas.yaml` versionado descreve cada prova: arquivos, banca, bloco do cargo no gabarito, regex de questão e de alternativa. O texto das provas é extraído pelo `pdf_text` já existente, sem as linhas `pcimarkpci`. Um parser genérico de gabarito pareia números e letras. Um extrator de questões, guiado pelo YAML, divide o texto em questões e marca as `incompleta` de forma conservadora. Tudo vai para a tabela `questoes` com `origem='prova'`. A classificação e a avaliação são comandos em lote, retomáveis, com cache em SQLite, respeitando a cota gratuita.

**Tech Stack:** Python 3.12, pypdf, PyYAML (nova dependência), SQLite, Typer, cliente LLM do Plano 1 (`FallbackClient`).

**Spec:** `docs/superpowers/specs/2026-12-16-rag-concursos-design.md` (§2.2, §3.5, §5, §8.5, §8.7, §11)

## Global Constraints

- Os PDFs de `ProvasEGabaritos/` **nunca** vão para o repositório. Linhas que começam com `pcimarkpci` são descartadas na extração (marca d'água com dados pessoais).
- Os testes que leem `ProvasEGabaritos/` são `@pytest.mark.slow` e fazem `pytest.skip` se a pasta não existir (o repositório público não a tem).
- Sem curadoria manual: na dúvida, a questão fica `incompleta` (fora de simulados). Um banco menor é aceito.
- Status em ordem de precedência: `incompleta` > `anulada` > `preliminar` > `ok`. Gabarito preliminar → `preliminar`.
- Classificação de baixa confiança → `doc_id = NULL` (tema "Geral").
- Avaliação in-sample: o relatório diz explicitamente que o material foi escrito a partir dessas provas e que os números tendem a ser otimistas.
- Lotes com LLM são retomáveis: cada resultado é persistido ao chegar. Em `LLMUnavailable` (ex.: cota), o lote para, mostra o progresso e sai com código 2, sem perder o que já foi feito.
- Nenhum dado pessoal ou texto de prova no relatório versionado: só métricas agregadas e ids de questão.
- O usuário faz os próprios commits. Os passos "Commit" deste plano significam: deixar os arquivos prontos e sugerir a mensagem; **não** rodar `git commit`.
- Comandos rodam a partir de `C:\Dev\RAG` com `py -m uv run ...`.

## Review Focus

1. **Gabarito com erro de digitação na numeração** (IBGE "61 61 63"): a grade deve virar 61..70 em sequência, sem deslocar as respostas.
2. **Questão com texto-base compartilhado** (Português/Inglês: "Leia o texto... questões de 02 a 04", ou "Texto" antes da questão 1 nas provas FGV): o texto-base vai anexado às questões do intervalo declarado. Uma questão que cita "texto"/"linha NN" sem texto-base anexado fica `incompleta`.
3. **Questão dependente de figura** ("Leia a tira", "charge", "figura abaixo", "imagem"): `incompleta`.
4. **Ruído de página dentro de uma alternativa** (rodapé `www.pciconcursos.com.br`, cabeçalho repetido da prova): não pode aparecer no texto da alternativa.
5. **Cota do LLM esgotando no meio de `classificar`/`avaliar`**: o que já foi feito fica salvo e a próxima execução continua de onde parou.

---

## Arquivos

- Create: `provas.yaml`: configuração das 7 provas.
- Create: `src/rag_concursos/provas/__init__.py`, `config.py` (carrega o YAML), `gabarito.py` (parser de gabarito), `extrator.py` (questões do texto da prova), `importador.py` (junta tudo e grava).
- Create: `src/rag_concursos/classificacao.py`: classificação de tema com LLM.
- Create: `src/rag_concursos/avaliacao.py`: métricas e relatório.
- Modify: `src/rag_concursos/storage/db.py`: tabelas `classificacoes` e `lote_cache`, e `replace_prova_questions`.
- Modify: `src/rag_concursos/config.py`: `provas_dir`, `provas_config`.
- Modify: `src/rag_concursos/cli.py`: comandos `importar-provas`, `classificar`, `avaliar`.
- Modify: `pyproject.toml` (pyyaml), `.env.example`, `README.md`.
- Create: `docs/avaliacao.md` (gerado pelo `rag avaliar`).
- Tests: `tests/test_provas_config.py`, `test_gabarito.py`, `test_extrator.py`, `test_importador.py`, `test_classificacao.py`, `test_avaliacao.py`, `test_provas_reais.py` (slow).

---

### Task 1: `provas.yaml` e carregador

**Files:**
- Create: `provas.yaml`, `src/rag_concursos/provas/__init__.py`, `src/rag_concursos/provas/config.py`
- Modify: `pyproject.toml` (adicionar `pyyaml`), `src/rag_concursos/config.py`, `.env.example`
- Test: `tests/test_provas_config.py`

**Interfaces:**
- Produces: `ProvaConfig` (dataclass frozen): `id: str`, `orgao: str`, `banca: str`, `ano: str`, `arquivo_prova: str`, `arquivo_gabarito: str`, `gabarito_status: str` ("preliminar"|"definitivo"), `bloco: str`, `questoes: int`, `alternativas: int` (4|5), `marcador: str` (regex com grupo 1 = número), `sequencial: bool`, `alternativa: str` (regex com grupo 1 = letra, grupo 2 = texto). `load_provas(path: Path) -> list[ProvaConfig]`.
- Produces: `Settings.provas_dir: Path = Path("ProvasEGabaritos")` e `Settings.provas_config: Path = Path("provas.yaml")`.

Valores de `provas.yaml` (levantados dos PDFs; a Task 3 confirma com o texto real e, se divergir, registra um Ruling):

| id | orgao | banca | ano | status | bloco | questoes | alternativas | marcador | sequencial | alternativa |
|---|---|---|---|---|---|---|---|---|---|---|
| ibge-2016 | IBGE | FGV | 2016 | preliminar | `Desenvolvimento de Aplicações - Web Mobile – Tipo 1` | 70 | 5 | `^(\d{1,2})\s*$` | true | `^\(([A-E])\)\s*(.*)$` |
| unicentro-2023 | UNICENTRO | UNICENTRO | 2023 | definitivo | `Função de Analista de Informática (Desenvolvimento de Sistemas)` | 40 | 4 | `^(\d{1,2})\)\s+(?=\S)` | true | `^([a-d])\)\s*(.*)$` |
| unesp-2026 | UNESP | Vunesp | 2026 | preliminar | `002. PROVA OBJETIVA` | 40 | 5 | `^(\d{2})\.\s+` | true | `^\(([A-E])\)\s*(.*)$` |
| brde-2025 | BRDE | Fundatec | 2025 | definitivo | `20 - C.08 - Analista de Sistemas - Subárea Desenvolvimento de Sistemas` | 56 | 5 | `^QUESTÃO\s+(\d{2})\s+[–-]` | false | `^([A-E])\)\s*(.*)$` |
| ifsp-2025 | IFSP | IFSP | 2025 | definitivo | `CARGO: ANALISTA DE TECNOLOGIA DA INFORMAÇÃO` | 50 | 4 | `^(\d{1,2})\s+(?=\S)` | true | `^\(\s*([A-D])\s*\)\s*(.*)$` |
| mpu-2025 | MPU | FGV | 2025 | preliminar | `A06 - Analista do MPU - Desenvolvimento de Sistemas - TIPO 1` | 80 | 5 | `^(\d{1,2})\s*$` | true | `^\(([A-E])\)\s*(.*)$` |
| crasp-2025 | CRA-SP | Quadrix | 2025 | preliminar | `2.14 ANALISTA II-DESENVOLVIMENTO DE SISTEMAS` | 50 | 5 | `^QUESTÃO\s+(\d{1,2})\s*$` | false | `^\(([A-E])\)\s*(.*)$` |

Arquivos: os nomes exatos em `ProvasEGabaritos/` (ex.: `analista_do_mpu_desenvolvimento_de_sistemas-MPU.pdf` / `gabarito-MPU-Slide05-T1.pdf`).

- [ ] **Step 1: Write the failing test**

```python
def test_carrega_as_sete_provas():
    provas = load_provas(Path("provas.yaml"))
    assert [p.id for p in provas] == ["ibge-2016", "unicentro-2023", "unesp-2026", "brde-2025",
                                      "ifsp-2025", "mpu-2025", "crasp-2025"]
    assert sum(p.questoes for p in provas) == 386
    mpu = next(p for p in provas if p.id == "mpu-2025")
    assert (mpu.banca, mpu.gabarito_status, mpu.alternativas) == ("FGV", "preliminar", 5)

def test_regex_invalida_falha_ao_carregar(tmp_path):
    # um YAML com marcador "(" deve levantar ValueError citando o id da prova
```

- [ ] **Step 2:** Run `py -m uv run pytest tests/test_provas_config.py -v`. Expected: FAIL (módulo inexistente).
- [ ] **Step 3:** Implement `load_provas`. Use `yaml.safe_load`. Compile os regexes no carregamento e transforme `re.error` em `ValueError(f"{id}: ...")`. Adicione `pyyaml` ao `pyproject.toml`, `provas_dir`/`provas_config` ao `Settings` e `PROVAS_DIR` ao `.env.example`.
- [ ] **Step 4:** Run the tests again. Expected: PASS.
- [ ] **Step 5: Commit** (sugerir ao usuário): `feat: configuração das provas reais (provas.yaml)`

### Task 2: Parser de gabarito

**Files:**
- Create: `src/rag_concursos/provas/gabarito.py`
- Test: `tests/test_gabarito.py`

**Interfaces:**
- Produces: `parse_gabarito(texto: str, bloco: str, total: int) -> dict[int, str | None]`: o número da questão vai para a letra; `None` significa anulada. Levanta `ValueError` se o bloco não for encontrado ou se não chegar a `total` respostas.

Algoritmo (não determinado pela assinatura):
1. Normalize espaços (`\s+` → um espaço) no texto e no `bloco`. Ache a **primeira** ocorrência do bloco, sem diferenciar maiúsculas, e use só o texto depois dela.
2. Tokenize em: número `\d{1,3}`; resposta `[A-E]\*?`; anulada `X`, `*` ou `anulada` (sem diferenciar maiúsculas). Ignore os demais tokens (`-`, `QUESTÃO`, `GABARITO`, palavras).
3. Agrupe números **consecutivos** em corridas. Uma corrida de 2+ números é reescrita como `range(primeiro, primeiro + len)`; isso conserta "61 61 63". Corridas de 1 número ficam como estão (formato em pares `1 C 11 A`).
4. Mantenha uma fila FIFO de números pendentes. Cada resposta ou anulada consome o primeiro pendente. Respostas sem número pendente são ignoradas.
5. Pare quando 1..`total` estiverem todos preenchidos. Números fora de 1..`total` são descartados.

- [ ] **Step 1: Write the failing tests** (textos sintéticos no formato de cada banca):

```python
GRADE = "Cargo X Tipo 1\n1 2 3 4 5\nC E D A E\nOutro cargo\n1 2 3 4 5\nA A A A A"
def test_grade():            assert parse_gabarito(GRADE, "cargo x tipo 1", 5) == {1:"C",2:"E",3:"D",4:"A",5:"E"}
def test_grade_com_numero_repetido():
    t = "B\n1 2 3\nA B C\n4 4 6\nD E A"      # erro de digitação estilo IBGE
    assert parse_gabarito(t, "B", 6) == {1:"A",2:"B",3:"C",4:"D",5:"E",6:"A"}
def test_pares_com_hifen():  assert parse_gabarito("BL\n01 - A 02 - C 03 - *", "BL", 3) == {1:"A",2:"C",3:None}
def test_colunas_intercaladas_e_asterisco_de_alteracao():
    t = "CARGO: Y\nQUESTÃO GABARITO QUESTÃO GABARITO\n1 C 3 anulada\n2 A* 4 B"
    assert parse_gabarito(t, "CARGO: Y", 4) == {1:"C",2:"A",3:None,4:"B"}
def test_x_anulada():        assert parse_gabarito("G\n1 2\nX A", "G", 2) == {1:None,2:"A"}
def test_bloco_com_espacos_diferentes(): assert parse_gabarito("TIPO  1\n1\nB", "TIPO 1", 1) == {1:"B"}
def test_bloco_ausente():    with pytest.raises(ValueError): parse_gabarito("nada", "Z", 1)
def test_respostas_insuficientes(): with pytest.raises(ValueError, match="2 de 3"): parse_gabarito("Z\n1 2\nA B", "Z", 3)
```

- [ ] **Step 2:** Run `py -m uv run pytest tests/test_gabarito.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement as described above.
- [ ] **Step 4:** Run the tests again. Expected: PASS.
- [ ] **Step 5: Commit** (sugerir): `feat: parser genérico de gabaritos`

### Task 3: Extrator de questões

**Files:**
- Create: `src/rag_concursos/provas/extrator.py`
- Test: `tests/test_extrator.py`, `tests/test_provas_reais.py` (slow)

**Interfaces:**
- Consumes: `ProvaConfig` (Task 1); `pdf_text.extract_pages(path) -> list[str]` (Plano 1).
- Produces: `QuestaoBruta` (dataclass): `numero: int`, `enunciado: str`, `alternativas: dict[str, str]` (letras maiúsculas), `texto_base: str | None`, `motivos_incompleta: list[str]`. Também `extrair_questoes(paginas: list[str], cfg: ProvaConfig) -> dict[int, QuestaoBruta]` e `limpar_linhas(paginas: list[str]) -> list[str]`.

Regras:
- `limpar_linhas`: junta as páginas e descarta linhas vazias, `pcimarkpci…`, `www.pciconcursos.com.br` e marcadores `=====PAGE`. Descarta também linhas de cabeçalho repetidas: qualquer linha, normalizada, que apareça em ≥ 3 páginas diferentes. Isso cobre os cabeçalhos como "Tipo 1 – Branca – Página N", depois de remover dígitos da comparação.
- **Marcadores:** uma linha que casa `cfg.marcador` inicia a questão `n`.
  - Com `sequencial=true`, só vale se `n == última + 1`, ou se `n == 1` e nenhuma questão começou ainda.
  - Com `sequencial=false`, vale se `n` ainda não apareceu e `1 ≤ n ≤ cfg.questoes`.
  - O resto da linha depois do marcador faz parte do enunciado.
- **Alternativas:** uma linha que casa `cfg.alternativa` abre a alternativa (letra em maiúscula). As linhas seguintes continuam a alternativa até a próxima alternativa ou o próximo marcador.
  - A última alternativa termina na primeira linha que casa uma "linha de fronteira": `^(Leia|Texto|TEXTO|Considere o texto|QUESTÕES DE|Língua|LÍNGUA|Conhecimentos|CONHECIMENTOS|MÓDULO|Raciocínio|Legislação|Inglês|Read)`. O que vem depois vira **preâmbulo** da próxima questão.
- **Texto-base:**
  - Um preâmbulo que contém "questões de NN a MM" (ou "NN e MM") vira texto-base das questões NN..MM.
  - Fora isso, o preâmbulo vira texto-base só da questão seguinte.
  - O texto que aparece antes da 1ª questão de uma prova (ex.: "Texto – A eficácia…" nas provas FGV) vira texto-base da questão 1.
- **Motivos de `incompleta`** (todos com teste):
  - `"alternativas"`: letras ≠ as `cfg.alternativas` primeiras letras de A–E, ou alguma alternativa vazia;
  - `"figura"`: o enunciado, o texto-base ou as alternativas casam `\b(figura|imagem|tira|charge|gr[aá]fico|ilustra[cç][aã]o|ilustrad[oa])\b` (palavra inteira, sem diferenciar maiúsculas);
  - `"texto-base"`: o enunciado cita `\b(texto|trecho|linhas? \d+|tira|poema|excerto|fragmento)\b` e a questão não tem texto-base;
  - `"vazia"`: o enunciado tem menos de 15 caracteres.

- [ ] **Step 1: Write the failing tests** (`test_extrator.py`, com um `cfg` sintético para cada estilo):

```python
def test_fgv_numero_sozinho_e_texto_base_da_q1()      # "Texto – X\n...\n1\nO título...\n(A)..(E)\n2\nPergunta\n(A)..(E)" → q1.texto_base contém "Texto – X"; q2 sem texto-base
def test_intervalo_de_texto_base()                    # "Leia o texto a seguir para responder às questões de 02 a 04:" → q2,q3,q4 com texto_base; q5 sem
def test_alternativa_em_varias_linhas()               # "(B) linha 1\ncontinua" → alternativas["B"] == "linha 1 continua"
def test_rodape_e_cabecalho_repetido_removidos()      # 3 páginas com "Prova X – Página N" e "www.pciconcursos.com.br" → nenhum aparece em alternativas
def test_marca_dagua_removida()                       # linha "pcimarkpci abc==" não aparece em nada
def test_sequencial_ignora_numero_fora_de_ordem()     # linha "19 out. 2025" no meio da q3 não inicia questão
def test_nao_sequencial_aceita_fora_de_ordem()        # BRDE: QUESTÃO 01, 02, 04, 05, 03 → todas as 5
def test_minusculas_viram_maiusculas()                # "a) x" → alternativas["A"]
def test_incompleta_figura()                          # "A figura abaixo representa..." → "figura" em motivos
def test_incompleta_texto_sem_base()                  # "De acordo com o texto, ..." sem preâmbulo → "texto-base" em motivos
def test_incompleta_alternativa_faltando()            # só (A)..(D) com cfg.alternativas=5 → "alternativas"
def test_questao_completa_sem_motivos()
```

- [ ] **Step 2:** Run `py -m uv run pytest tests/test_extrator.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement the rules above.
- [ ] **Step 4:** Run the tests again. Expected: PASS.
- [ ] **Step 5: Real test** (`tests/test_provas_reais.py`, `@pytest.mark.slow`, skip se `ProvasEGabaritos/` não existir). Para cada prova do YAML:
  - `extrair_questoes` encontra **exatamente** `cfg.questoes` questões, numeradas 1..N;
  - `parse_gabarito` devolve N respostas;
  - pelo menos 60% das questões ficam sem `motivos_incompleta`;
  - nenhuma alternativa contém `pciconcursos` ou `pcimarkpci`.

  Run `py -m uv run pytest tests/test_provas_reais.py -m slow -v`. Quando falhar por formato real, ajuste o extrator ou o YAML e registre um Ruling para cada ajuste. **Não** baixe o limiar de 60% para fazer passar sem antes olhar quais motivos dominam.
- [ ] **Step 6: Commit** (sugerir): `feat: extrator de questões das provas`

### Task 4: Importador e comando `importar-provas`

**Files:**
- Create: `src/rag_concursos/provas/importador.py`
- Modify: `src/rag_concursos/storage/db.py`, `src/rag_concursos/cli.py`
- Test: `tests/test_importador.py`, `tests/test_db.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: Tasks 1–3; `Question` (models.py, Plano 1).
- Produces:
  - `importar_prova(cfg: ProvaConfig, provas_dir: Path) -> tuple[list[Question], ResumoProva]`;
  - `ResumoProva(id, total, ok, preliminar, anulada, incompleta, motivos: dict[str, int])`;
  - `db.replace_prova_questions(conn, prova_id: str, questoes: list[Question]) -> None`. Apaga as questões `origem='prova'` cujo id começa com `prv-{prova_id}-` e insere as novas, numa transação.
- Question id: `f"prv-{cfg.id}-{numero:02d}"`. Os campos são:
  - `origem="prova"`, `doc_id=None`;
  - `banca`, `orgao`, `ano` vindos do cfg;
  - `enunciado`: texto-base + `"\n\n"` + enunciado, quando houver texto-base;
  - `gabarito`: a letra, ou `None` se anulada;
  - `comentario=None`, `trechos_fonte=[]`;
  - `status`: pela precedência das Global Constraints.
- CLI: `rag importar-provas [--prova ID]`. Para cada prova, imprime `ibge-2016: 70 questões (ok 41, preliminar 0, anulada 1, incompleta 28; motivos: texto-base 15, figura 9, ...)`.
  - Pasta ausente: `_erro("Pasta de provas não encontrada: ...")`.
  - Arquivo ausente ou gabarito inválido: mensagem por prova e continua com as demais; sai com código 2 se alguma falhou.

- [ ] **Step 1: Write the failing tests:**
  - `test_importador.py`:
    - `test_status_por_precedencia`: com monkeypatch de `extract_pages` devolvendo um texto sintético, uma anulada que também é incompleta deve ficar `incompleta`; uma questão boa de prova preliminar deve ficar `preliminar`.
    - `test_texto_base_prefixa_enunciado`.
    - `test_id_e_metadados`.
  - `test_db.py`:
    - `test_replace_prova_questions_nao_toca_outras_provas_nem_material`.
  - `test_cli.py`:
    - `test_importar_provas_pasta_ausente_sai_2`;
    - `test_importar_provas_imprime_resumo`, usando um `provas.yaml` temporário com uma prova sintética e um `extract_pages` monkeypatchado.
- [ ] **Step 2:** Run `py -m uv run pytest tests/test_importador.py tests/test_db.py tests/test_cli.py -v`. Expected: FAIL nos novos.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `py -m uv run pytest`. Expected: tudo PASS.
- [ ] **Step 5: Real run:** `py -m uv run rag importar-provas`.
  - Expected: 7 linhas de resumo, 386 questões no total, nenhuma prova com falha.
  - Anote no ledger os totais por status.
  - Abra 3 questões `ok` aleatórias de provas diferentes (`sqlite3` ou um script) e confira à mão, contra o texto extraído, que enunciado, alternativas e gabarito batem. Se não baterem, é bug: debug sistemático.
- [ ] **Step 6: Commit** (sugerir): `feat: importação das provas reais para o banco de questões`

### Task 5: Classificação de tema (`rag classificar`)

**Files:**
- Create: `src/rag_concursos/classificacao.py`
- Modify: `src/rag_concursos/storage/db.py`, `src/rag_concursos/cli.py`
- Test: `tests/test_classificacao.py`

**Interfaces:**
- Consumes: `db.load_questions(conn, "prova")`, `LLMClient.complete`, `LLMUnavailable`, e os temas (`doc_id`, `tema`) da tabela `documentos`.
- Produces:
  - Tabela `classificacoes(questao_id TEXT PRIMARY KEY, doc_id INTEGER, confianca TEXT NOT NULL, modelo TEXT NOT NULL)`, com `doc_id` NULL significando "Geral".
  - `db.save_classificacao(conn, questao_id, doc_id, confianca, modelo)` e `db.load_classificacoes(conn) -> dict[str, int | None]`.
  - `db.load_questions` passa a preencher `Question.doc_id` das questões de prova com a classificação, quando existir. Assim, reimportar provas não perde as classificações.
  - `classificar_pendentes(conn, llm, modelo: str, limite: int | None = None, progresso: Callable[[int, int], None] | None = None) -> ResumoClassificacao(feitas: int, pendentes: int, geral: int, interrompido: bool)`.
- Prompt (system): "Você classifica questões de concurso de TI no tema mais adequado de uma lista. Responda só com JSON: {\"doc\": <número do DOC ou 0 se nenhum servir>, \"confianca\": \"alta\"|\"media\"|\"baixa\"}". O user leva a lista `DOC NN – Tema` (25 linhas), o enunciado (truncado em 1500 caracteres) e as alternativas.
- Mapeamento da resposta:
  - JSON inválido, `doc` fora de 1..25, `doc == 0` ou `confianca == "baixa"` vira `doc_id=None`, salvo com a confiança recebida (ou "invalida").
  - O JSON pode vir dentro de ```` ``` ````: extraia o primeiro `{...}`.
- Questões `incompleta` não são classificadas. Questões já classificadas são puladas.
- `LLMUnavailable`: para o lote e devolve `interrompido=True`.
- CLI:
  - `rag classificar [--limite N]` imprime `Classificadas: X (Geral: Y). Pendentes: Z.`
  - Se interrompido, imprime também: "Cota do LLM atingida ou provedor indisponível; rode de novo mais tarde para continuar." e sai com código 2.

- [ ] **Step 1: Write the failing tests** (com `FakeLLM` do conftest):
  - `test_classifica_e_persiste`
  - `test_baixa_confianca_vira_geral`
  - `test_json_invalido_vira_geral`
  - `test_json_em_bloco_de_codigo`
  - `test_pula_ja_classificadas_e_incompletas`
  - `test_interrompe_em_llm_unavailable_e_retoma`: 1ª execução, a FakeLLM levanta `LLMUnavailable` na 2ª chamada, resultando em 1 salva e `interrompido`; a 2ª execução classifica só as restantes.
  - `test_reimportar_mantem_classificacao`.
- [ ] **Step 2:** Run `py -m uv run pytest tests/test_classificacao.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `py -m uv run pytest`. Expected: PASS.
- [ ] **Step 5: Real run:** `py -m uv run rag classificar --limite 20`.
  - Confira 5 classificações à mão. Se mais de 1 estiver errada, ajuste o prompt e registre um Ruling.
  - Depois rode sem `--limite`; pode levar mais de um dia de cota.
  - Anote no ledger a distribuição por DOC e quantas caíram em Geral.
- [ ] **Step 6: Commit** (sugerir): `feat: classificação de tema das questões de prova`

### Task 6: Avaliação (`rag avaliar`) e relatório

**Files:**
- Create: `src/rag_concursos/avaliacao.py`, `docs/avaliacao.md` (gerado)
- Modify: `src/rag_concursos/storage/db.py`, `src/rag_concursos/cli.py`, `README.md`
- Test: `tests/test_avaliacao.py`

**Interfaces:**
- Consumes: `HybridRetriever.search(query, k, doc_ids, secoes) -> list[Hit]` (Hit tem `.chunk.doc_id`), `build_user_prompt` (answer.py), `LLMClient`, `db.load_questions`.
- Produces:
  - Tabela `lote_cache(chave TEXT PRIMARY KEY, valor TEXT NOT NULL)`, com `db.lote_get` e `db.lote_put`. É separada de `cache_respostas` para não ser apagada pelo `ingest`.
  - `consulta_da_questao(q: Question) -> str`: enunciado + alternativas, truncado em 2000 caracteres.
  - `responder_letra(q: Question, llm, hits: list[Hit] | None) -> str | None`. Com hits, monta o prompt com os trechos; sem hits, sem trechos. Pede "Responda só com a letra da alternativa correta." e extrai a última letra válida isolada (`\b([A-E])\b`) entre as alternativas da questão. Sem letra, devolve `None`.
  - `avaliar(conn, retriever, llm, modelo: str, k: int = 5, limite: int | None = None, progresso=None) -> RelatorioAvaliacao`.
  - `render_markdown(r: RelatorioAvaliacao, data: str) -> str`.
- **Conjuntos:**
  - `prova`: status `ok` ou `preliminar`, com gabarito.
  - `material`: status `ok`, das questões do Plano 1.
- **Métricas:**
  1. **Recuperação@k:** fração das questões com `doc_id` conhecido (material: o próprio; prova: classificado e ≠ Geral) cujo top-k contém um trecho daquele DOC. Não usa LLM. Reporte com e sem DOC 24 (legislação, spec §11).
  2. **Acerto com RAG** e **acerto sem RAG**: fração de respostas iguais ao gabarito, por conjunto e por banca. `None` conta como erro.
- **Cache:** a chave é `sha256(modo|questao_id|modelo|k)`, onde modo é `rag` ou `semrag`. Uma resposta só é salva depois de obtida. `LLMUnavailable` para o lote e o relatório sai **parcial**: ele diz quantas questões foram avaliadas de quantas.
- **Relatório:**
  - Tabelas com as métricas, mais N e data.
  - Modelo de embeddings e modelo de LLM.
  - O aviso in-sample, literal: "Avaliação in-sample: o material de estudo foi escrito a partir destas mesmas provas, então estes números tendem a ser otimistas e não medem generalização para provas novas."
  - Nenhum texto de questão. Na seção "Erros com RAG", só ids.
- **CLI:** `rag avaliar [--limite N] [--k 5]` grava `docs/avaliacao.md` e imprime um resumo. Interrompido: grava o parcial e sai com código 2, com a mesma mensagem de cota da Task 5.
- **README:** seção "Avaliação" com link para `docs/avaliacao.md` e o aviso in-sample.

- [ ] **Step 1: Write the failing tests** (`retriever_doc01` + `FakeLLM`):
  - `test_responder_letra_extrai_letra`: casos "B", "Resposta: (C).", "A alternativa correta é D", e "nenhuma" → None.
  - `test_letra_fora_das_alternativas_e_none`: questão de 4 alternativas e resposta "E" → None.
  - `test_recuperacao_conta_doc_no_topk`
  - `test_acerto_rag_e_semrag_separados`
  - `test_cache_evita_rechamar`: 2ª chamada de `avaliar` com uma FakeLLM vazia não chama nada.
  - `test_interrupcao_gera_relatorio_parcial`
  - `test_markdown_tem_aviso_in_sample_e_nao_tem_enunciado`
  - `test_geral_fica_fora_da_recuperacao`
- [ ] **Step 2:** Run `py -m uv run pytest tests/test_avaliacao.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `py -m uv run pytest`. Expected: PASS.
- [ ] **Step 5: Real run:**
  - `py -m uv run rag avaliar --limite 30`. Expected: `docs/avaliacao.md` gerado com números plausíveis (acerto com RAG ≥ sem RAG não é garantido; registre o que sair).
  - Depois rode sem limite, ao longo de quantos dias a cota exigir.
- [ ] **Step 6: Commit** (sugerir): `feat: avaliação do RAG com provas reais e relatório`

---

## Fora deste plano

- Calibrar o retrieval (pesos BM25/denso, k, tamanho de chunk, modelo de embeddings): faz parte do próximo ciclo, usando `rag avaliar` como métrica.
- Simulados, desempenho e revisão: Plano 3.
