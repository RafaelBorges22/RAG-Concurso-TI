"""`rag migrar-sqlite`: traz histórico, classificações, provas e cache de lotes dos `.db` antigos."""

import hashlib
import json
import sqlite3

import pytest
from typer.testing import CliRunner

from banco_teste import novo_banco_url
from rag_concursos import cli
from rag_concursos.storage import db
from rag_concursos.storage import desempenho_db as ddb
from rag_concursos.storage.migrar_sqlite import MigracaoRecusada, migrar

# Schemas do SQLite como eram antes da troca (commit ed6277b).
SCHEMA_RAG = """
CREATE TABLE documentos (doc_id INTEGER PRIMARY KEY, tema TEXT NOT NULL, prioridade TEXT NOT NULL,
    questoes_levantamento INTEGER, arquivo TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE trechos (id TEXT PRIMARY KEY, doc_id INTEGER NOT NULL, tema TEXT NOT NULL, prioridade TEXT NOT NULL,
    secao TEXT NOT NULL, pagina_inicial INTEGER NOT NULL, pagina_final INTEGER NOT NULL, texto TEXT NOT NULL);
CREATE TABLE questoes (id TEXT PRIMARY KEY, origem TEXT NOT NULL, doc_id INTEGER, banca TEXT, orgao TEXT, ano TEXT,
    enunciado TEXT NOT NULL, alternativas TEXT NOT NULL, gabarito TEXT, comentario TEXT, status TEXT NOT NULL,
    trechos_fonte TEXT NOT NULL);
CREATE TABLE cache_respostas (chave TEXT PRIMARY KEY, valor TEXT NOT NULL,
    criado_em TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE classificacoes (questao_id TEXT PRIMARY KEY, doc_id INTEGER, confianca TEXT NOT NULL,
    modelo TEXT NOT NULL);
CREATE TABLE lote_cache (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
"""

SCHEMA_DESEMPENHO = """
CREATE TABLE simulados (
    id INTEGER PRIMARY KEY AUTOINCREMENT, criado_em TEXT NOT NULL, filtros TEXT NOT NULL);
CREATE TABLE simulado_questoes (
    simulado_id INTEGER NOT NULL REFERENCES simulados(id), ordem INTEGER NOT NULL,
    questao_id TEXT NOT NULL, PRIMARY KEY (simulado_id, ordem));
CREATE TABLE respostas (
    id INTEGER PRIMARY KEY AUTOINCREMENT, simulado_id INTEGER REFERENCES simulados(id),
    questao_id TEXT NOT NULL, alternativa TEXT NOT NULL, correta INTEGER NOT NULL,
    respondido_em TEXT NOT NULL, UNIQUE (simulado_id, questao_id));
CREATE TABLE revisao (
    questao_id TEXT PRIMARY KEY, acertos_seguidos INTEGER NOT NULL, ultima_tentativa TEXT NOT NULL);
"""

ALTS = {"A": "Um", "B": "Dois", "C": "Três", "D": "Quatro", "E": "Cinco"}


def _questao(id_, origem, doc_id=None):
    return (id_, origem, doc_id, "FGV", "TJ", "2024", f"Enunciado {id_}", json.dumps(ALTS, ensure_ascii=False),
            "B", "Comentário", "oficial", json.dumps(["t1", "t2"]))


@pytest.fixture
def origens(tmp_path):
    rag = tmp_path / "rag.db"
    with sqlite3.connect(rag) as c:
        c.executescript(SCHEMA_RAG)
        c.execute("INSERT INTO documentos VALUES (1, 'Redes', 'alta', 3, 'redes.pdf', 'h')")
        c.execute("INSERT INTO trechos VALUES ('mat-1-t1', 1, 'Redes', 'alta', 'Teoria', 1, 2, 'texto')")
        c.executemany("INSERT INTO questoes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      [_questao("prv-fgv-2024-1", "prova"), _questao("prv-fgv-2024-2", "prova"),
                       _questao("mat-1-1", "material", 1)])
        c.execute("INSERT INTO cache_respostas (chave, valor) VALUES ('k', 'v')")
        c.executemany("INSERT INTO classificacoes VALUES (?, ?, ?, ?)",
                      [("prv-fgv-2024-1", 1, "alta", "modelo-x"), ("prv-fgv-2024-2", None, "baixa", "modelo-x")])
        c.execute("INSERT INTO lote_cache VALUES ('lote-1', '{\"r\": 1}')")
    c.close()
    desempenho = tmp_path / "desempenho.db"
    with sqlite3.connect(desempenho) as c:
        c.executescript(SCHEMA_DESEMPENHO)
        c.execute("INSERT INTO simulados VALUES (7, '2026-12-01T10:00:00+00:00', ?)",
                  (json.dumps({"tema": "Redes", "n": 2}, ensure_ascii=False),))
        c.executemany("INSERT INTO simulado_questoes VALUES (7, ?, ?)",
                      [(0, "prv-fgv-2024-1"), (1, "mat-1-1")])
        c.executemany("INSERT INTO respostas VALUES (?, ?, ?, ?, ?, ?)", [
            (3, 7, "prv-fgv-2024-1", "B", 1, "2026-12-01T10:01:00+00:00"),
            (4, 7, "mat-1-1", "A", 0, "2026-12-01T10:02:00+00:00"),
            (5, None, "prv-fgv-2024-2", "C", 0, "2026-12-02T09:00:00+00:00"),
        ])
        c.execute("INSERT INTO revisao VALUES ('mat-1-1', 0, '2026-12-01T10:02:00+00:00')")
    c.close()
    return rag, desempenho


def test_migra_historico_mantendo_ids(origens, conn):
    rag, desempenho = origens
    contagens = migrar(rag, desempenho, conn)

    s = ddb.carregar_simulado(conn, 7)
    assert s == ddb.SimuladoRow(7, "2026-12-01T10:00:00+00:00", {"tema": "Redes", "n": 2},
                                ["prv-fgv-2024-1", "mat-1-1"])
    assert ddb.listar_respostas(conn) == [
        ddb.RespostaRow(3, 7, "prv-fgv-2024-1", "B", True, "2026-12-01T10:01:00+00:00"),
        ddb.RespostaRow(4, 7, "mat-1-1", "A", False, "2026-12-01T10:02:00+00:00"),
        ddb.RespostaRow(5, None, "prv-fgv-2024-2", "C", False, "2026-12-02T09:00:00+00:00"),
    ]
    assert ddb.revisao_listar(conn) == [ddb.RevisaoRow("mat-1-1", 0, "2026-12-01T10:02:00+00:00")]
    assert contagens["simulados"] == 1
    assert contagens["simulado_questoes"] == 2
    assert contagens["respostas"] == 3
    assert contagens["revisao"] == 1

    assert ddb.criar_simulado(conn, {}, [], ddb.agora_iso()) == 8
    assert ddb.inserir_resposta(conn, None, "x", "A", True, ddb.agora_iso()) == 6


def test_migra_classificacoes_provas_e_lotes(origens, conn):
    rag, desempenho = origens
    contagens = migrar(rag, desempenho, conn)

    provas = {q.id: q for q in db.load_questions(conn, origem="prova")}
    assert set(provas) == {"prv-fgv-2024-1", "prv-fgv-2024-2"}
    q = provas["prv-fgv-2024-1"]
    assert q.alternativas == ALTS
    assert q.trechos_fonte == ["t1", "t2"]
    assert (q.banca, q.orgao, q.ano, q.gabarito, q.status) == ("FGV", "TJ", "2024", "B", "oficial")
    assert db.load_classificacoes(conn) == {"prv-fgv-2024-1": 1, "prv-fgv-2024-2": None}
    assert db.lote_get(conn, "lote-1") == '{"r": 1}'
    assert contagens["questoes"] == 2
    assert contagens["classificacoes"] == 2
    assert contagens["lote_cache"] == 1


def test_nao_migra_material(origens, conn):
    rag, desempenho = origens
    migrar(rag, desempenho, conn)

    assert db.load_questions(conn, origem="material") == []
    assert db.load_chunks(conn) == {}
    assert db.get_doc_hashes(conn) == {}
    assert db.cache_get(conn, "k") is None


def test_segunda_migracao_e_recusada(origens, conn):
    rag, desempenho = origens
    migrar(rag, desempenho, conn)

    with pytest.raises(MigracaoRecusada):
        migrar(rag, desempenho, conn)

    assert len(ddb.listar_simulados(conn)) == 1
    assert len(ddb.listar_respostas(conn)) == 3
    assert len(db.load_questions(conn, origem="prova")) == 2


def test_recusa_se_ja_houver_respostas_sem_simulado(origens, conn):
    rag, desempenho = origens
    ddb.inserir_resposta(conn, None, "q", "A", True, ddb.agora_iso())

    with pytest.raises(MigracaoRecusada):
        migrar(rag, desempenho, conn)

    assert db.load_questions(conn, origem="prova") == []


def test_provas_ja_importadas_nao_quebram_a_migracao(origens, conn):
    """`rag importar-provas` pode ter rodado antes: as questões que já estão no banco ficam como estão."""
    rag, desempenho = origens
    with sqlite3.connect(rag) as c:
        linha = c.execute("SELECT * FROM questoes WHERE id = 'prv-fgv-2024-1'").fetchone()
    c.close()
    conn.execute("INSERT INTO questoes VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s::jsonb)",
                 (*linha[:6], "Enunciado novo", *linha[7:]))

    contagens = migrar(rag, desempenho, conn)

    provas = {q.id: q for q in db.load_questions(conn, origem="prova")}
    assert provas["prv-fgv-2024-1"].enunciado == "Enunciado novo"
    assert set(provas) == {"prv-fgv-2024-1", "prv-fgv-2024-2"}
    assert contagens["questoes"] == 1


def test_arquivos_de_origem_nao_mudam(origens, conn):
    rag, desempenho = origens
    antes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (rag, desempenho)]

    migrar(rag, desempenho, conn)

    assert [hashlib.sha256(p.read_bytes()).hexdigest() for p in (rag, desempenho)] == antes


def test_arquivo_ausente_pula_aquela_parte(origens, conn, tmp_path):
    rag, desempenho = origens

    contagens = migrar(tmp_path / "nao-existe.db", desempenho, conn)

    assert contagens["questoes"] == 0
    assert contagens["respostas"] == 3
    assert not (tmp_path / "nao-existe.db").exists()


def test_cli_migrar_sqlite_imprime_contagens(origens, monkeypatch):
    rag, desempenho = origens
    monkeypatch.setenv("DATABASE_URL", novo_banco_url())

    r = CliRunner().invoke(cli.app, ["migrar-sqlite", "--rag-db", str(rag), "--desempenho-db", str(desempenho)])

    assert r.exit_code == 0, r.output
    assert "respostas: 3" in r.output
    assert "simulados: 1" in r.output

    r = CliRunner().invoke(cli.app, ["migrar-sqlite", "--rag-db", str(rag), "--desempenho-db", str(desempenho)])
    assert r.exit_code == 2
    assert "já tem histórico" in r.output
