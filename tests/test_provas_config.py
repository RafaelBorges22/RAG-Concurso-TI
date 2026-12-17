from pathlib import Path

import pytest

from rag_concursos.provas.config import load_provas


def test_carrega_as_sete_provas():
    provas = load_provas(Path("provas.yaml"))
    assert [p.id for p in provas] == ["ibge-2016", "unicentro-2023", "unesp-2026", "brde-2025",
                                      "ifsp-2025", "mpu-2025", "crasp-2025"]
    assert sum(p.questoes for p in provas) == 386
    mpu = next(p for p in provas if p.id == "mpu-2025")
    assert (mpu.banca, mpu.gabarito_status, mpu.alternativas) == ("FGV", "preliminar", 5)
    assert mpu.ano == "2025"


def test_regex_invalida_falha_ao_carregar(tmp_path):
    yaml_path = tmp_path / "provas.yaml"
    yaml_path.write_text(
        "provas:\n"
        "  - id: quebrada-1\n"
        "    orgao: X\n"
        "    banca: Y\n"
        "    ano: '2020'\n"
        "    arquivo_prova: p.pdf\n"
        "    arquivo_gabarito: g.pdf\n"
        "    gabarito_status: definitivo\n"
        "    bloco: B\n"
        "    questoes: 1\n"
        "    alternativas: 4\n"
        "    marcador: '('\n"
        "    sequencial: true\n"
        "    alternativa: '^([a-d])\\)\\s*(.*)$'\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="quebrada-1"):
        load_provas(yaml_path)
