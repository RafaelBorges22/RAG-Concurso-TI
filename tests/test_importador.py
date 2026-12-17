import pytest

from rag_concursos.provas import importador
from rag_concursos.provas.config import ProvaConfig

GABARITO = "GABARITO\n1 A\n2 B\n3 C\n"


def _cfg(**kw):
    base = dict(
        id="teste-2025", orgao="Órgão X", banca="Banca Y", ano="2025",
        arquivo_prova="prova.pdf", arquivo_gabarito="gab.pdf", gabarito_status="definitivo",
        bloco="GABARITO", questoes=3, alternativas=4,
        marcador=r"^QUESTÃO (\d+)\b", sequencial=True, alternativa=r"^\(([A-D])\)\s*(.*)$",
    )
    base.update(kw)
    return ProvaConfig(**base)


def _q(n, enunciado="Qual é a resposta correta para esta pergunta?"):
    return (f"QUESTÃO {n}\n{enunciado}\n(A) um\n(B) dois\n(C) três\n(D) quatro\n")


def _patch(monkeypatch, prova, gab=GABARITO):
    def fake(path):
        return [prova] if path.name == "prova.pdf" else [gab]

    monkeypatch.setattr(importador, "extract_pages", fake)


def _importar(tmp_path, monkeypatch, cfg, prova, gab=GABARITO):
    (tmp_path / "prova.pdf").write_bytes(b"")
    (tmp_path / "gab.pdf").write_bytes(b"")
    _patch(monkeypatch, prova, gab)
    return importador.importar_prova(cfg, tmp_path)


def test_status_por_precedencia(tmp_path, monkeypatch):
    # Q1 boa; Q2 anulada e incompleta (falta alternativa D); Q3 anulada e boa.
    prova = (_q(1) + "QUESTÃO 2\nQual é a resposta correta para esta pergunta?\n(A) um\n(B) dois\n(C) três\n"
             + _q(3))
    gab = "GABARITO\n1 A\n2 X\n3 X\n"
    qs, r = _importar(tmp_path, monkeypatch, _cfg(gabarito_status="preliminar"), prova, gab)
    assert [q.status for q in qs] == ["preliminar", "incompleta", "anulada"]
    assert qs[1].gabarito is None and qs[2].gabarito is None
    assert (r.total, r.ok, r.preliminar, r.anulada, r.incompleta) == (3, 0, 1, 1, 1)
    assert r.motivos == {"alternativas": 1}


def test_status_ok_se_definitivo(tmp_path, monkeypatch):
    qs, r = _importar(tmp_path, monkeypatch, _cfg(), _q(1) + _q(2) + _q(3))
    assert [q.status for q in qs] == ["ok"] * 3
    assert [q.gabarito for q in qs] == ["A", "B", "C"]
    assert r.ok == 3 and r.motivos == {}


def test_texto_base_prefixa_enunciado(tmp_path, monkeypatch):
    base = "Texto " + "base de apoio com bastante conteúdo para passar do mínimo. " * 3
    prova = _q(1) + base + "\n" + _q(2) + _q(3)
    qs, _ = _importar(tmp_path, monkeypatch, _cfg(), prova)
    assert qs[1].enunciado.startswith(base.strip())
    assert qs[1].enunciado.endswith("\n\nQual é a resposta correta para esta pergunta?")
    assert "\n\n" not in qs[0].enunciado


def test_id_e_metadados(tmp_path, monkeypatch):
    qs, _ = _importar(tmp_path, monkeypatch, _cfg(), _q(1) + _q(2) + _q(3))
    q = qs[0]
    assert q.id == "prv-teste-2025-01"
    assert (q.origem, q.doc_id, q.banca, q.orgao, q.ano) == ("prova", None, "Banca Y", "Órgão X", "2025")
    assert (q.comentario, q.trechos_fonte) == (None, [])
    assert q.alternativas["A"] == "um"


def test_numeros_diferentes_levanta(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="teste-2025"):
        _importar(tmp_path, monkeypatch, _cfg(), _q(1) + _q(2))


def test_arquivo_ausente_levanta(tmp_path):
    with pytest.raises(FileNotFoundError):
        importador.importar_prova(_cfg(), tmp_path)
