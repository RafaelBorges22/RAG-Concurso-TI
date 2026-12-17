"""Teste lento contra os PDFs reais (pasta ProvasEGabaritos/, fora do git)."""

from functools import cache
from pathlib import Path

import pytest

from rag_concursos.config import Settings
from rag_concursos.pdf_text import extract_pages
from rag_concursos.provas.config import ProvaConfig, load_provas
from rag_concursos.provas.extrator import QuestaoBruta, extrair_questoes
from rag_concursos.provas.gabarito import parse_gabarito

_SETTINGS = Settings()
_PASTA = Path(_SETTINGS.provas_dir)
_PROVAS = load_provas(Path(_SETTINGS.provas_config))
_IDS = [p.id for p in _PROVAS]
_MIN_COMPLETAS = 0.6

# IFSP: layout em duas colunas que o pypdf lê fora de ordem; alternativas de uma questão caem
# em outra e o extrator, conservador, marca essas questões como incompletas (27 de 50 completas).
_ABAIXO_DO_LIMIAR = {"ifsp-2025"}


@cache
def _questoes(cfg: ProvaConfig) -> dict[int, QuestaoBruta]:
    if not _PASTA.is_dir():
        pytest.skip(f"pasta {_PASTA} não existe")
    return extrair_questoes(extract_pages(_PASTA / cfg.arquivo_prova), cfg)


@pytest.mark.slow
@pytest.mark.parametrize("cfg", _PROVAS, ids=_IDS)
def test_prova_real(cfg):
    questoes = _questoes(cfg)
    assert sorted(questoes) == list(range(1, cfg.questoes + 1))

    gabarito = "\n".join(extract_pages(_PASTA / cfg.arquivo_gabarito))
    assert len(parse_gabarito(gabarito, cfg.bloco, cfg.questoes)) == cfg.questoes

    for q in questoes.values():
        for texto in (q.enunciado, q.texto_base or "", *q.alternativas.values()):
            assert "pciconcursos" not in texto and "pcimarkpci" not in texto, q.numero


@pytest.mark.slow
@pytest.mark.parametrize(
    "cfg",
    [
        pytest.param(
            p,
            marks=pytest.mark.xfail(
                p.id in _ABAIXO_DO_LIMIAR, strict=True, reason="layout em colunas lido fora de ordem"
            ),
        )
        for p in _PROVAS
    ],
    ids=_IDS,
)
def test_prova_real_maioria_completa(cfg):
    questoes = _questoes(cfg)
    completas = sum(1 for q in questoes.values() if not q.motivos_incompleta)
    assert completas >= _MIN_COMPLETAS * cfg.questoes, f"{completas}/{cfg.questoes} completas"
