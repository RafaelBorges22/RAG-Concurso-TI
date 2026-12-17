# Plano 3: simulados, desempenho e revisão de erros

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Permitir estudar com o banco de questões: montar simulados por tema, banca e origem, responder vendo gabarito, explicação e trecho do material, acompanhar o acerto por tema e por banca, e manter a lista de revisão de erros. Tudo exposto por uma API FastAPI (que o front do Plano 4 vai consumir) e por comandos de terminal.

**Architecture:** A lógica de estudo fica em `rag_concursos/estudo/`, em funções puras que recebem questões e linhas do banco e não conhecem HTTP. O histórico do usuário (simulados, respostas, revisão) vai para um SQLite próprio, `data/desempenho.db`, separado do `rag.db`: assim apagar e reconstruir o banco de questões não apaga o histórico, e o modo demo futuro pode trocar esse armazenamento por `localStorage` sem tocar na lógica. A API (`rag_concursos/api/`) e a CLI são camadas finas sobre essas funções. Simulados, respostas, desempenho e revisão **não chamam LLM**; só `/api/perguntar` chama.

**Tech Stack:** Python 3.12, SQLite, FastAPI e uvicorn (novas dependências), httpx (dev, para o `TestClient`), Typer, e o que já existe dos Planos 1 e 2 (`Question`, `db.load_questions`, `HybridRetriever`, `answer_question`).

**Spec:** `docs/superpowers/specs/2026-12-16-rag-concursos-design.md` (§3.2, §3.3, §3.4, §5, §8.8, §8.9, §8.10, §11)

## Global Constraints

- Questões `anulada` e `incompleta` **nunca** entram em simulado nem em revisão (spec §5). Elegível = status `ok` ou `preliminar`, com gabarito presente entre as alternativas.
- Toda questão exibida leva `origem` e `status`; `preliminar` é o selo "gabarito preliminar" (spec §3.2).
- Uma questão sai da revisão após **2 acertos seguidos** (spec §3.4).
- Sugestão de foco cruza acerto baixo com a prioridade A/B/M do tema (spec §3.4).
- Questões do DOC 24 e questões sem tema ("Geral") entram em simulados com o gabarito oficial, mas **sem** trecho do material (spec §11).
- O gabarito e o comentário de uma questão só saem da API depois que ela foi respondida.
- Sem custo: nenhuma chamada de LLM fora de `/api/perguntar`. O servidor escuta em `127.0.0.1` por padrão.
- Testes usam só texto sintético; nenhum texto de prova real, nenhuma linha `pcimarkpci`, nada do `.env`.
- O usuário faz os próprios commits. Os passos "Commit" significam: deixar os arquivos prontos e sugerir a mensagem; **não** rodar `git commit` nem `git add`.
- Fins de linha: o repositório mistura CRLF e LF com `core.autocrlf=false`. Antes de editar um arquivo rastreado, rode `git ls-files --eol <arquivo>` e preserve o fim de linha do índice (`cli.py` e `README.md` são CRLF; `db.py`, `config.py` e os testes são LF). Arquivos novos em LF.
- Comandos rodam a partir de `C:\Dev\RAG` com `py -m uv run ...`.

## Review Focus

1. **O banco de questões muda por baixo do histórico** (reimportar provas ou reingerir o material remove ou troca uma questão que já tem resposta, está num simulado ou na revisão): desempenho, revisão e `GET /api/simulados/{id}` não podem quebrar. Respostas de questões que não existem mais são ignoradas nas estatísticas; o simulado mostra as questões que restam.
2. **Questão que virou `incompleta` ou `anulada` depois de entrar num simulado ou na revisão:** não pode mais ser respondida (erro claro) e some da lista de revisão.
3. **Resposta em dobro** (duplo clique, reenvio) para a mesma questão do mesmo simulado: a segunda é recusada e não conta duas vezes.
4. **Filtros com menos questões que o pedido, ou nenhuma:** menos → simulado menor, informando quantas vieram; nenhuma → erro claro. Vale também para "distribuição real" quando um tema não tem questões suficientes.
5. **Letra inválida** (minúscula, "E" numa questão de 4 alternativas, vazia, "X"): minúscula é normalizada; as demais são recusadas e **não** viram resposta errada.

---

## Arquivos

- Create: `src/rag_concursos/storage/desempenho_db.py`: esquema e acesso ao `desempenho.db`.
- Create: `src/rag_concursos/estudo/__init__.py`, `selecao.py` (quais questões entram num simulado), `respostas.py` (registrar resposta e regra da revisão), `desempenho.py` (estatísticas e foco), `apoio.py` (trecho do material para uma questão).
- Create: `src/rag_concursos/api/__init__.py`, `app.py` (rotas), `schemas.py` (modelos pydantic de entrada e saída).
- Modify: `src/rag_concursos/config.py` (`desempenho_db`), `src/rag_concursos/storage/db.py` (`load_temas`), `src/rag_concursos/cli.py` (`servir`, `simulado`, `desempenho`), `pyproject.toml`, `.env.example`, `README.md`.
- Tests: `tests/test_desempenho_db.py`, `test_selecao.py`, `test_respostas.py`, `test_desempenho.py`, `test_api.py`, e acréscimos em `tests/test_cli.py`, `tests/test_db.py`, `tests/conftest.py`.

Helper de teste compartilhado (Task 1 cria em `tests/conftest.py`):

```python
def questao(id="q1", origem="prova", doc_id=1, banca="FGV", status="ok", gabarito="A",
            alternativas=None, comentario=None) -> Question:
    """Question sintética; alternativas padrão A–E com texto 'alt X'."""
```

---

### Task 1: Banco de desempenho

**Files:**
- Create: `src/rag_concursos/storage/desempenho_db.py`
- Modify: `src/rag_concursos/config.py`, `.env.example`, `tests/conftest.py`
- Test: `tests/test_desempenho_db.py`

**Interfaces:**
- Produces: `Settings.desempenho_db` (property, como `db_path`): `data_dir / "desempenho.db"`.
- Produces (em `desempenho_db.py`):
  - `connect(path: Path | str) -> sqlite3.Connection`: `row_factory = sqlite3.Row`, cria o esquema, `PRAGMA foreign_keys = ON`.
  - `SimuladoRow(id: int, criado_em: str, filtros: dict, questao_ids: list[str])` (ids na ordem do simulado).
  - `RespostaRow(id: int, simulado_id: int | None, questao_id: str, alternativa: str, correta: bool, respondido_em: str)`.
  - `RevisaoRow(questao_id: str, acertos_seguidos: int, ultima_tentativa: str)`.
  - `criar_simulado(conn, filtros: dict, questao_ids: list[str], agora: str) -> int` (faz commit).
  - `carregar_simulado(conn, simulado_id: int) -> SimuladoRow | None`; `listar_simulados(conn) -> list[SimuladoRow]` (por id).
  - `inserir_resposta(conn, simulado_id: int | None, questao_id: str, alternativa: str, correta: bool, agora: str) -> int`.
  - `listar_respostas(conn, simulado_id: int | None = None) -> list[RespostaRow]` (por id; `None` = todas).
  - `revisao_get(conn, questao_id: str) -> int | None`; `revisao_set(conn, questao_id: str, acertos_seguidos: int, agora: str) -> None`; `revisao_remover(conn, questao_id: str) -> None`; `revisao_listar(conn) -> list[RevisaoRow]` (por `ultima_tentativa`, depois `questao_id`).
  - `agora_iso() -> str`: UTC, `isoformat(timespec="seconds")`.
- `inserir_resposta`, `revisao_set` e `revisao_remover` **não** fazem commit: quem chama usa `with conn:` para gravar resposta e revisão na mesma transação.

Esquema (spec §8.8; `simulado_questoes` é acréscimo necessário para guardar quais questões e em que ordem):

```sql
CREATE TABLE IF NOT EXISTS simulados (
    id INTEGER PRIMARY KEY AUTOINCREMENT, criado_em TEXT NOT NULL, filtros TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS simulado_questoes (
    simulado_id INTEGER NOT NULL REFERENCES simulados(id), ordem INTEGER NOT NULL,
    questao_id TEXT NOT NULL, PRIMARY KEY (simulado_id, ordem));
CREATE TABLE IF NOT EXISTS respostas (
    id INTEGER PRIMARY KEY AUTOINCREMENT, simulado_id INTEGER REFERENCES simulados(id),
    questao_id TEXT NOT NULL, alternativa TEXT NOT NULL, correta INTEGER NOT NULL,
    respondido_em TEXT NOT NULL, UNIQUE (simulado_id, questao_id));
CREATE TABLE IF NOT EXISTS revisao (
    questao_id TEXT PRIMARY KEY, acertos_seguidos INTEGER NOT NULL, ultima_tentativa TEXT NOT NULL);
```

- [ ] **Step 1: Write the failing tests** (`tests/test_desempenho_db.py`, banco em `tmp_path`):

```python
def test_criar_e_carregar_simulado_preserva_ordem_e_filtros():
    sid = criar_simulado(conn, {"quantidade": 3}, ["q3", "q1", "q2"], "2026-12-17T10:00:00+00:00")
    s = carregar_simulado(conn, sid)
    assert (s.questao_ids, s.filtros, s.criado_em) == (["q3", "q1", "q2"], {"quantidade": 3}, "2026-12-17T10:00:00+00:00")
def test_carregar_simulado_inexistente_e_none()
def test_respostas_por_simulado_e_todas()          # 2 no simulado, 1 avulsa (simulado_id None) → 2, e 3 no total; correta é bool
def test_resposta_duplicada_no_mesmo_simulado_levanta_integrity_error()   # sqlite3.IntegrityError
def test_respostas_avulsas_podem_repetir_a_questao()                      # simulado_id None duas vezes → 2 linhas
def test_revisao_set_get_remover_listar()          # listar em ordem de ultima_tentativa; get de ausente → None
def test_sem_commit_nada_persiste()                # inserir_resposta fora de `with conn`, conn.rollback() → listar_respostas == []
def test_reabrir_banco_mantem_dados()              # fecha, connect de novo → simulado continua lá
def test_settings_desempenho_db()                  # Settings(data_dir=tmp).desempenho_db == tmp / "desempenho.db"
```

- [ ] **Step 2:** Run `py -m uv run pytest tests/test_desempenho_db.py -v`. Expected: FAIL (módulo inexistente).
- [ ] **Step 3:** Implement `desempenho_db.py` com o esquema acima, a property em `Settings`, o helper `questao(...)` em `tests/conftest.py` e um comentário em `.env.example` dizendo que o histórico fica em `DATA_DIR/desempenho.db`.
- [ ] **Step 4:** Run the tests again. Expected: PASS.
- [ ] **Step 5: Commit** (sugerir): `feat: banco de desempenho (simulados, respostas, revisão)`

### Task 2: Seleção das questões de um simulado

**Files:**
- Create: `src/rag_concursos/estudo/__init__.py`, `src/rag_concursos/estudo/selecao.py`
- Test: `tests/test_selecao.py`

**Interfaces:**
- Consumes: `Question` (models.py); helper `questao` do conftest.
- Produces:
  - `Filtros` (dataclass frozen): `doc_ids: tuple[int, ...] | None = None`, `bancas: tuple[str, ...] | None = None`, `origens: tuple[str, ...] | None = None`, `quantidade: int = 10`, `distribuicao_real: bool = False`, `somente_revisao: bool = False`; método `to_dict() -> dict` (listas no lugar de tuplas, para virar JSON).
  - `MAX_QUANTIDADE = 100`.
  - `elegivel(q: Question) -> bool`.
  - `distribuicao_real(questoes: list[Question]) -> dict[int, float]`.
  - `cotas(distribuicao: dict[int, float], n: int) -> dict[int, int]`.
  - `selecionar(questoes: list[Question], filtros: Filtros, respondidas: set[str], em_revisao: list[str], rng: random.Random) -> list[Question]`.

Regras:
- `elegivel`: status em `{"ok", "preliminar"}`, `gabarito` não nulo e presente nas chaves de `alternativas`.
- Filtros: `doc_ids` → `q.doc_id` na lista (questões sem tema só entram quando `doc_ids` é `None`); `bancas` → comparação sem diferenciar maiúsculas; `origens` → igualdade.
- `quantidade` fora de `1..MAX_QUANTIDADE` → `ValueError`. Nenhuma questão no resultado → `ValueError("Nenhuma questão atende aos filtros.")`. Menos que o pedido → devolve as que houver.
- **Preferência:** questões fora de `respondidas` vêm antes das já respondidas. Cada grupo é embaralhado com `rng`.
- `somente_revisao`: só questões elegíveis que estão em `em_revisao`, **na ordem de `em_revisao`** (a mais antiga primeiro), até `quantidade`, respeitando os outros filtros. Ignora `distribuicao_real` e a preferência.
- `distribuicao_real(questoes)`: proporção por `doc_id` entre as questões de `origem == "prova"` com `doc_id` conhecido, **de qualquer status** (é a distribuição das provas, não do que é respondível). Soma 1. Sem nenhuma → `{}`.
- `cotas`: maior resto. `floor(p * n)` para cada DOC; as vagas que sobram vão para os maiores restos, desempate pelo menor `doc_id`.
- Seleção com `distribuicao_real=True`: restrinja a distribuição aos `doc_ids` do filtro (se houver) e renormalize; para cada DOC pegue até a sua cota (com a preferência acima); o que faltar é completado com o resto do conjunto filtrado (qualquer DOC, inclusive sem tema), também com a preferência; no fim embaralhe a lista. Distribuição vazia → comporta-se como `distribuicao_real=False`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_elegivel():
    assert elegivel(questao(status="ok")) and elegivel(questao(status="preliminar"))
    assert not elegivel(questao(status="anulada", gabarito=None))
    assert not elegivel(questao(status="incompleta"))
    assert not elegivel(questao(gabarito="E", alternativas={"A": "x", "B": "y"}))
def test_anulada_e_incompleta_nunca_entram()        # banco com 1 ok + 1 anulada + 1 incompleta, quantidade=10 → só a ok
def test_filtro_por_doc_banca_e_origem()            # banca "fgv" casa com "FGV"
def test_sem_tema_so_entra_sem_filtro_de_doc()      # doc_id=None: entra com doc_ids=None, não entra com doc_ids=(1,)
def test_menos_questoes_que_o_pedido_devolve_as_que_ha()   # 3 elegíveis, quantidade=10 → 3
def test_nenhuma_questao_levanta_value_error()      # match="Nenhuma questão"
def test_quantidade_invalida()                      # 0 e 101 → ValueError
def test_prefere_nao_respondidas()                  # 5 questões, 3 respondidas, quantidade=2 → exatamente as 2 novas
def test_completa_com_respondidas_quando_faltam_novas()    # quantidade=4 → as 2 novas + 2 respondidas
def test_mesma_semente_mesma_selecao()              # random.Random(7) duas vezes → listas iguais
def test_cotas_maior_resto():
    assert cotas({1: 0.5, 2: 0.3, 3: 0.2}, 10) == {1: 5, 2: 3, 3: 2}
    assert cotas({1: 0.5, 2: 0.3, 3: 0.2}, 3) == {1: 1, 2: 1, 3: 1}
    assert cotas({1: 0.5, 2: 0.5}, 3) == {1: 2, 2: 1}          # empate → menor doc_id
def test_distribuicao_real_conta_provas_de_qualquer_status()   # 3 de prova no DOC 1 (uma incompleta) + 1 no DOC 2 + material ignorado → {1: 0.75, 2: 0.25}
def test_selecao_com_distribuicao_real_respeita_cotas()        # 8 provas DOC 1, 8 DOC 2 em proporção 75/25, quantidade=4 → 3 do DOC 1 e 1 do DOC 2
def test_distribuicao_real_completa_quando_tema_nao_tem_questoes()  # cota 3 para um DOC com 1 elegível → ainda devolve 4
def test_somente_revisao_segue_a_ordem_da_revisao() # em_revisao=["q3","q1"], q3 e q1 elegíveis → [q3, q1]
def test_somente_revisao_ignora_questao_que_virou_incompleta()
def test_filtros_to_dict()                          # tuplas viram listas; json.dumps funciona
```

- [ ] **Step 2:** Run `py -m uv run pytest tests/test_selecao.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement as regras acima.
- [ ] **Step 4:** Run the tests again. Expected: PASS.
- [ ] **Step 5: Commit** (sugerir): `feat: seleção de questões para simulados`

### Task 3: Registrar resposta e regra da revisão

**Files:**
- Create: `src/rag_concursos/estudo/respostas.py`
- Test: `tests/test_respostas.py`

**Interfaces:**
- Consumes: `desempenho_db` (Task 1), `elegivel` (Task 2).
- Produces:
  - `ACERTOS_PARA_SAIR = 2`.
  - `RespostaInvalida(ValueError)` e `RespostaDuplicada(ValueError)`.
  - `ResultadoResposta` (dataclass frozen): `questao_id: str`, `alternativa: str`, `correta: bool`, `gabarito: str`, `comentario: str | None`, `status: str`, `em_revisao: bool`, `acertos_seguidos: int`.
  - `registrar_resposta(conn, q: Question, alternativa: str, simulado_id: int | None, agora: str) -> ResultadoResposta`.
  - `questoes_em_revisao(conn, questoes: dict[str, Question]) -> list[tuple[Question, RevisaoRow]]`: só as que ainda existem e são elegíveis, na ordem de `revisao_listar`.

Regras de `registrar_resposta`:
- `alternativa` passa por `strip().upper()`. Se não for uma das letras da questão → `RespostaInvalida`. Questão não elegível → `RespostaInvalida`.
- Com `simulado_id`: simulado inexistente ou questão fora dele → `RespostaInvalida`; questão já respondida nele → `RespostaDuplicada` (traduza o `sqlite3.IntegrityError`).
- Resposta e revisão são gravadas numa única transação (`with conn:`); se algo falhar, nada fica gravado.
- Revisão:
  - errou → `revisao_set(q.id, 0, agora)`; resultado `em_revisao=True, acertos_seguidos=0`.
  - acertou e está na revisão com `n` → `n + 1`; se `n + 1 >= ACERTOS_PARA_SAIR`, `revisao_remover` e resultado `em_revisao=False, acertos_seguidos=2`; senão `revisao_set` e resultado `em_revisao=True, acertos_seguidos=n + 1`.
  - acertou e não está na revisão → não mexe; resultado `em_revisao=False, acertos_seguidos=0`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_acerto_fora_da_revisao_nao_cria_revisao()
def test_erro_entra_na_revisao_com_zero()
def test_sai_da_revisao_apos_dois_acertos_seguidos():
    # erra, acerta (em_revisao True, acertos 1), acerta (em_revisao False, acertos 2) → revisao_get == None
def test_erro_zera_a_sequencia()                    # erra, acerta, erra → acertos_seguidos 0; precisa de mais 2 acertos
def test_letra_minuscula_e_normalizada()            # "b" com gabarito "B" → correta, alternativa gravada "B"
@pytest.mark.parametrize("letra", ["", "X", "E", "AB"])
def test_letra_invalida_e_recusada_e_nao_grava(letra)   # questão de 4 alternativas; RespostaInvalida; listar_respostas == [] e revisao vazia
def test_questao_nao_elegivel_e_recusada()          # incompleta e anulada → RespostaInvalida
def test_resposta_em_dobro_no_simulado_e_recusada_e_nao_conta_duas_vezes()  # RespostaDuplicada; 1 linha; revisão não muda na 2ª
def test_questao_fora_do_simulado_e_recusada()
def test_simulado_inexistente_e_recusado()
def test_resposta_avulsa_pode_repetir()             # simulado_id None duas vezes → 2 linhas
def test_questoes_em_revisao_ignora_removidas_e_nao_elegiveis()  # revisão com q1 (ok), q2 (sumiu do banco), q3 (virou incompleta) → só q1
```

- [ ] **Step 2:** Run `py -m uv run pytest tests/test_respostas.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests again. Expected: PASS.
- [ ] **Step 5: Commit** (sugerir): `feat: registro de respostas e revisão de erros`

### Task 4: Desempenho e sugestão de foco

**Files:**
- Create: `src/rag_concursos/estudo/desempenho.py`
- Modify: `src/rag_concursos/storage/db.py`
- Test: `tests/test_desempenho.py`, `tests/test_db.py`

**Interfaces:**
- Consumes: `RespostaRow`, `SimuladoRow` (Task 1); `elegivel` (Task 2).
- Produces:
  - `db.load_temas(conn) -> dict[int, tuple[str, str]]`: `doc_id → (tema, prioridade)` da tabela `documentos`.
  - Constantes: `PESO_PRIORIDADE = {"A": 3, "M": 2, "B": 1}`, `MIN_RESPOSTAS_FOCO = 5`, `LIMIAR_FOCO = 0.8`, `MAX_FOCO = 5`.
  - `LinhaTema(doc_id: int | None, tema: str, prioridade: str | None, respondidas: int, acertos: int)`, com property `taxa -> float | None` (`None` quando `respondidas == 0`).
  - `LinhaBanca(banca: str, respondidas: int, acertos: int)`, com a mesma property.
  - `LinhaSimulado(id: int, criado_em: str, total: int, respondidas: int, acertos: int)`.
  - `ItemFoco(doc_id: int, tema: str, prioridade: str, respondidas: int, taxa: float, score: float)`.
  - `Desempenho(respondidas: int, acertos: int, por_tema: list[LinhaTema], por_banca: list[LinhaBanca], historico: list[LinhaSimulado], foco: list[ItemFoco], nao_praticados: list[LinhaTema])`.
  - `calcular(respostas: list[RespostaRow], simulados: list[SimuladoRow], questoes: dict[str, Question], temas: dict[int, tuple[str, str]]) -> Desempenho` (função pura).

Regras:
- Cada resposta conta (tentativa a tentativa), não só a última por questão.
- Respostas cuja `questao_id` não está em `questoes` são ignoradas em tudo.
- `por_tema`: uma linha por tema com pelo menos uma resposta, em ordem de `doc_id`; questões sem tema vão para a linha `doc_id=None, tema="Geral", prioridade=None`, por último. Um `doc_id` ausente de `temas` usa `tema=f"DOC {doc_id:02d}"` e `prioridade=None`.
- `por_banca`: em ordem alfabética; banca nula vira `"Sem banca"`.
- `historico`: um por simulado, em ordem de `id`; `total` = questões do simulado; `respondidas` e `acertos` só das respostas daquele simulado.
- Prioridade: use a primeira letra do texto (`"A (se houver discursiva)"` → `"A"`); letra fora de `PESO_PRIORIDADE` deixa o tema fora de `foco` e de `nao_praticados`.
- `foco`: temas com `respondidas >= MIN_RESPOSTAS_FOCO` e `taxa < LIMIAR_FOCO`; `score = (1 - taxa) * PESO_PRIORIDADE[prioridade]`; ordenado por `score` decrescente, desempate por `doc_id`; no máximo `MAX_FOCO`. "Geral" nunca entra.
- `nao_praticados`: temas de prioridade `A` com `respondidas < MIN_RESPOSTAS_FOCO` que tenham ao menos uma questão elegível em `questoes`; em ordem de `doc_id`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_totais_e_por_tema()                        # 3 respostas no DOC 1 (2 certas), 1 no DOC 2 (errada) → respondidas 4, acertos 2; linhas na ordem 1, 2
def test_sem_tema_vai_para_geral_por_ultimo()
def test_por_banca_em_ordem_alfabetica_e_sem_banca()
def test_resposta_de_questao_removida_e_ignorada()  # questao_id fora de `questoes` não entra em nenhum total
def test_historico_por_simulado()                   # simulado de 3 questões com 2 respostas (1 certa) → total 3, respondidas 2, acertos 1; avulsas fora
def test_foco_cruza_acerto_e_prioridade():
    # DOC 1 (A): 5 respostas, 2 certas → taxa 0.4, score 1.8
    # DOC 2 (B): 5 respostas, 0 certas → taxa 0.0, score 1.0
    # DOC 3 (M): 5 respostas, 2 certas → taxa 0.4, score 1.2
    assert [(i.doc_id, round(i.score, 2)) for i in d.foco] == [(1, 1.8), (3, 1.2), (2, 1.0)]
def test_foco_exige_minimo_de_respostas()           # 4 respostas erradas num tema A → fora do foco
def test_foco_ignora_tema_acima_do_limiar()         # 5 respostas, 4 certas (0.8) → fora
def test_foco_limita_a_cinco()
def test_prioridade_com_texto_extra_usa_a_primeira_letra()   # "A (se houver discursiva)"
def test_nao_praticados_so_prioridade_a_com_questoes_elegiveis()  # A sem respostas e com questão ok → entra; A só com incompletas → não; M → não
def test_taxa_none_sem_respostas()
# tests/test_db.py
def test_load_temas()                               # replace_document de 2 docs → {1: ("SQL", "A"), 2: ("Modelagem", "M")}
```

- [ ] **Step 2:** Run `py -m uv run pytest tests/test_desempenho.py tests/test_db.py -v`. Expected: FAIL nos novos.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `py -m uv run pytest`. Expected: tudo PASS.
- [ ] **Step 5: Commit** (sugerir): `feat: desempenho por tema e banca com sugestão de foco`

### Task 5: API FastAPI e comando `rag servir`

**Files:**
- Create: `src/rag_concursos/api/__init__.py`, `src/rag_concursos/api/app.py`, `src/rag_concursos/api/schemas.py`, `src/rag_concursos/estudo/apoio.py`
- Modify: `src/rag_concursos/cli.py`, `pyproject.toml`
- Test: `tests/test_api.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: Tasks 1–4; `db.connect`, `db.load_questions`, `db.load_temas`; `build_retriever`, `HybridRetriever.search`, `Hit`; `answer_question` e `Answer`/`Citation` (answer.py); `consulta_da_questao` (avaliacao.py); `LLMUnavailable`; `format_fonte` (models.py).
- Produces:
  - `apoio.DOC_SEM_TRECHO = 24` e `apoio.trechos_de_apoio(q: Question, retriever: HybridRetriever | None, k: int = 2) -> list[Hit]`: `[]` se `retriever` é `None`, se `q.doc_id` é `None` ou se é o DOC 24; senão `retriever.search(consulta_da_questao(q), k=k, doc_ids=[q.doc_id])`.
  - `create_app(settings: Settings, embedder_factory: Callable[[Settings], Embedder] | None = None, llm_factory: Callable[[Settings], LLMClient] | None = None) -> FastAPI`. As fábricas padrão são as da CLI (`E5Embedder`, `build_llm`); os testes passam fakes.
  - CLI: `rag servir [--host 127.0.0.1] [--port 8000]` (roda `uvicorn.run(create_app(Settings()), ...)`).
- Dependências novas: `fastapi`, `uvicorn` (projeto); `httpx` (grupo dev). Use `py -m uv add`.

Decisões:
- Uma conexão SQLite por requisição para cada banco (`rag.db` e `desempenho.db`), fechada no fim.
- O retriever é construído sob demanda, uma vez por processo. Se o índice não existir (`RuntimeError` do `build_retriever`), os endpoints de estudo seguem funcionando com `trechos: []`; `/api/perguntar` responde 503 com a mensagem.
- Erros: `ValueError` da seleção e `RespostaInvalida` → 422 com `detail`; `RespostaDuplicada` → 409; simulado ou questão inexistente → 404; `LLMUnavailable` → 503.
- Rotas sob `/api` (a raiz fica livre para a SPA do Plano 4).

Rotas e formatos:

| Rota | Entrada | Saída |
|---|---|---|
| `GET /api/filtros` | — | `{"temas": [{"doc_id", "tema", "prioridade", "questoes"}], "bancas": [str], "origens": [str], "sem_tema": int}`. `questoes` e `sem_tema` contam só elegíveis. |
| `POST /api/simulados` | `{"doc_ids"?, "bancas"?, "origens"?, "quantidade": 10, "distribuicao_real": false, "somente_revisao": false}` | 201, `Simulado` |
| `GET /api/simulados/{id}` | — | `Simulado` |
| `POST /api/respostas` | `{"questao_id", "alternativa", "simulado_id"?}` | `Resultado` |
| `GET /api/desempenho` | — | os campos de `Desempenho`, com `taxa` em cada linha |
| `GET /api/revisao` | — | `{"questoes": [QuestaoPublica + {"acertos_seguidos", "ultima_tentativa"}]}` |
| `POST /api/perguntar` | `{"pergunta", "doc_ids"?, "secoes"?}` | `{"texto", "recusou", "sem_citacao", "citacoes": [{"n", "fonte", "doc_id", "tema"}]}` |

- `QuestaoPublica`: `id`, `origem`, `status`, `banca`, `orgao`, `ano`, `doc_id`, `tema` (nome do tema ou `"Geral"`), `enunciado`, `alternativas`. **Sem** `gabarito` e **sem** `comentario`.
- `Simulado`: `{"id", "criado_em", "filtros", "solicitadas": int, "questoes": [QuestaoPublica + {"ordem", "resposta": Resultado | null}], "indisponiveis": [str]}`.
  - `solicitadas` é a `quantidade` pedida; `len(questoes)` é quantas vieram.
  - `resposta` vem preenchida só nas questões já respondidas naquele simulado.
  - `indisponiveis` lista os ids do simulado que não existem mais no banco de questões.
- `Resultado`: `{"questao_id", "alternativa", "correta", "gabarito", "comentario", "status", "em_revisao", "acertos_seguidos", "trechos": [{"fonte", "texto"}]}`, com `fonte` vindo de `format_fonte`. Em `GET /api/simulados/{id}` os `trechos` das respostas antigas vêm `[]` (não refaz a busca).
- Para criar um simulado: carregue as questões, `listar_respostas` (para `respondidas`), `revisao_listar` (para `em_revisao`), chame `selecionar` com `random.Random()` e grave com `criar_simulado(conn, filtros.to_dict(), ids, agora_iso())`.

- [ ] **Step 1: Write the failing tests** (`tests/test_api.py`; fixture `cliente` monta `tmp_path/data` com `rag.db` semeado com questões sintéticas via `replace_document`/`replace_prova_questions`, `Settings(data_dir=...)`, `create_app` com `FakeEmbedder` e `FakeLLM`, e devolve `TestClient`):

```python
def test_filtros_lista_temas_bancas_e_conta_so_elegiveis()
def test_criar_simulado_nao_expoe_gabarito_nem_comentario():
    r = cliente.post("/api/simulados", json={"quantidade": 2})
    assert r.status_code == 201
    assert all("gabarito" not in q and "comentario" not in q and q["resposta"] is None for q in r.json()["questoes"])
def test_simulado_nunca_traz_anulada_nem_incompleta()
def test_simulado_menor_que_o_pedido_informa_solicitadas()    # 3 elegíveis, quantidade 10 → solicitadas 10, 3 questões
def test_filtros_sem_questao_devolve_422()                    # banca inexistente
def test_quantidade_invalida_devolve_422()
def test_responder_devolve_gabarito_comentario_e_status()     # questão preliminar → "status": "preliminar"
def test_responder_letra_invalida_devolve_422_e_nao_grava()   # depois GET /api/desempenho → respondidas 0
def test_responder_duas_vezes_no_simulado_devolve_409()       # desempenho conta 1
def test_responder_questao_inexistente_devolve_404()
def test_get_simulado_mostra_resposta_so_das_respondidas()
def test_get_simulado_inexistente_devolve_404()
def test_get_simulado_com_questao_removida_do_banco()         # apaga a questão do rag.db → 200, id em "indisponiveis", demais questões presentes
def test_revisao_lista_erradas_e_some_apos_dois_acertos()
def test_simulado_somente_revisao()
def test_desempenho_apos_respostas()                          # 2 respostas (1 certa) → respondidas 2, acertos 1, por_tema e por_banca coerentes
def test_estudo_funciona_sem_indice()                         # sem `ingest`: responder → 200 com "trechos": []
def test_trechos_de_apoio_com_indice()                        # fixture com o DOC 01 ingerido (FakeEmbedder) e questão doc_id=1 → trechos não vazio, fonte começa com "DOC 01"
def test_doc_24_e_sem_tema_nao_trazem_trechos()               # apoio.trechos_de_apoio direto
def test_perguntar_devolve_texto_e_citacoes()                 # índice do DOC 01 + FakeLLM(["Resposta [1]."])
def test_perguntar_sem_llm_devolve_503()                      # FakeLLM(LLMUnavailable("cota"))
def test_perguntar_sem_indice_devolve_503()
# tests/test_cli.py
def test_servir_chama_uvicorn_em_localhost()                  # monkeypatch de uvicorn.run; host "127.0.0.1", port 8000 por padrão
```

- [ ] **Step 2:** Run `py -m uv run pytest tests/test_api.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `apoio.py`, `schemas.py`, `app.py` e o comando `servir`.
- [ ] **Step 4:** Run `py -m uv run pytest`. Expected: tudo PASS, sem warnings.
- [ ] **Step 5: Real run:** `py -m uv run rag servir` e, em outro terminal:
  - `curl http://127.0.0.1:8000/api/filtros` → 25 temas e as 6 bancas.
  - Crie um simulado de 3 questões com `curl -X POST .../api/simulados`, responda uma com `/api/respostas` e confira que vêm gabarito e (para questão do material) comentário e trechos.
  - `curl .../api/desempenho` → 1 resposta.
  - Encerre o servidor. Anote no relatório os status HTTP obtidos, sem colar texto de questão. Esse teste grava no `data/desempenho.db` real: antes de começar, se o arquivo já existir, copie-o para fora do repositório e restaure a cópia ao terminar; se não existir, apague-o ao terminar.
- [ ] **Step 6: Commit** (sugerir): `feat: API de simulados, respostas, desempenho e revisão`

### Task 6: Estudo pelo terminal e README

**Files:**
- Modify: `src/rag_concursos/cli.py`, `README.md`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: Tasks 1–4 (a CLI não passa pela API nem carrega o índice).
- Produces:
  - `rag simulado [-n 10] [--doc N ...] [--banca NOME ...] [--origem prova|material ...] [--distribuicao-real] [--revisao]`: cria o simulado, mostra uma questão por vez (cabeçalho com origem, banca/órgão/ano, tema e, se for o caso, "gabarito preliminar"), lê a letra com `typer.prompt`, registra, mostra certo/errado, o gabarito e o comentário quando houver; no fim, `Acertos: X de Y`.
  - `rag desempenho`: totais, tabela por tema, tabela por banca, "Foco sugerido", "Ainda não praticados" e quantas questões estão na revisão.

Regras:
- Letra inválida no prompt: mostra a mensagem do erro e pergunta de novo a mesma questão (não registra).
- Resposta vazia ou `s` no prompt encerra o simulado; as respostas já dadas ficam salvas e o placar parcial é mostrado.
- Filtros sem questão: `_erro` com a mensagem da seleção (código 2).
- `rag desempenho` sem nenhuma resposta: imprime "Nenhuma resposta registrada ainda." e sai com código 0.

- [ ] **Step 1: Write the failing tests** (`CliRunner` com `input=`; bancos em `tmp_path` via variável `DATA_DIR`, semeados com questões sintéticas):

```python
def test_simulado_registra_respostas_e_mostra_placar()        # 2 questões, input "A\nB\n" → "Acertos: 1 de 2"; 2 linhas em respostas
def test_simulado_letra_invalida_pergunta_de_novo()           # input "X\nA\n" numa questão → 1 resposta gravada
def test_simulado_encerra_com_s_e_mantem_respostas()          # input "A\ns\n" em 3 questões → "Acertos: 1 de 1", 1 linha
def test_simulado_mostra_selo_preliminar()                    # "gabarito preliminar" na saída
def test_simulado_sem_questoes_sai_2()
def test_simulado_revisao_usa_a_lista_de_revisao()
def test_desempenho_sem_respostas()                           # "Nenhuma resposta registrada ainda.", exit 0
def test_desempenho_mostra_tema_banca_e_foco()
```

- [ ] **Step 2:** Run `py -m uv run pytest tests/test_cli.py -v`. Expected: FAIL nos novos.
- [ ] **Step 3:** Implement os dois comandos.
- [ ] **Step 4:** Run `py -m uv run pytest`. Expected: tudo PASS.
- [ ] **Step 5: README:** seção "Estudar" com `rag simulado`, `rag desempenho` e `rag servir` (e a lista de rotas `/api/...`); diga que o histórico fica em `data/desempenho.db`, fora do git, e que sobrevive a reconstruir o `rag.db`; atualize o status do projeto, a lista de comandos e o bloco de estrutura. Não invente números.
- [ ] **Step 6: Real run:** `py -m uv run rag simulado -n 3` respondendo de verdade, depois `py -m uv run rag desempenho`. Confira que o placar bate com as respostas dadas. Proteja o `data/desempenho.db` real do mesmo jeito que na Task 5 (copiar antes e restaurar depois, ou apagar se não existia).
- [ ] **Step 7: Commit** (sugerir): `feat: simulado e desempenho pelo terminal`

---

## Fora deste plano

- Interface web (SPA servida pelo FastAPI): Plano 4.
- Questões geradas por IA (`origem='ia'`) e sua verificação: plano próprio; a seleção já aceita a origem.
- Modo demo (`localStorage`, limite por IP, deploy no Hugging Face Spaces): Plano 5. A lógica de `estudo/` é pura justamente para ser reaproveitada lá.
- Calibrar a busca e recuperar as questões do IFSP (extração em duas colunas).
