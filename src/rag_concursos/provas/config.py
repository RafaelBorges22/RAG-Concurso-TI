"""Configuração das provas reais, lida de provas.yaml."""

import re
from dataclasses import dataclass, fields
from pathlib import Path

import yaml

_STATUS = ("preliminar", "definitivo")
_ALTERNATIVAS = (4, 5)


@dataclass(frozen=True)
class ProvaConfig:
    id: str
    orgao: str
    banca: str
    ano: str
    arquivo_prova: str
    arquivo_gabarito: str
    gabarito_status: str  # "preliminar" | "definitivo"
    bloco: str
    questoes: int
    alternativas: int  # 4 | 5
    marcador: str  # regex; grupo 1 = número da questão
    sequencial: bool
    alternativa: str  # regex; grupo 1 = letra, grupo 2 = texto


def _montar(item: object, posicao: int) -> ProvaConfig:
    if not isinstance(item, dict):
        raise ValueError(f"prova #{posicao}: esperado um mapeamento")
    pid = str(item.get("id", f"#{posicao}"))
    esperados = {f.name for f in fields(ProvaConfig)}
    faltando = esperados - item.keys()
    if faltando:
        raise ValueError(f"{pid}: campos ausentes: {sorted(faltando)}")
    extras = item.keys() - esperados
    if extras:
        raise ValueError(f"{pid}: campos desconhecidos: {sorted(extras)}")
    if item["gabarito_status"] not in _STATUS:
        raise ValueError(f"{pid}: gabarito_status inválido: {item['gabarito_status']!r}")
    if item["alternativas"] not in _ALTERNATIVAS:
        raise ValueError(f"{pid}: alternativas inválido: {item['alternativas']!r}")
    for campo in ("marcador", "alternativa"):
        try:
            re.compile(item[campo])
        except (re.error, TypeError) as e:
            raise ValueError(f"{pid}: regex inválida em {campo}: {e}") from e
    return ProvaConfig(**item)


def load_provas(path: Path) -> list[ProvaConfig]:
    """Lê o YAML (chave `provas:`) e valida cada prova."""
    dados = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(dados, dict) or not isinstance(dados.get("provas"), list):
        raise ValueError(f"{path}: esperada a chave 'provas' com uma lista")
    return [_montar(item, i) for i, item in enumerate(dados["provas"], start=1)]
