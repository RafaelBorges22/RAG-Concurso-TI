"""Importador: junta config, gabarito e extrator e produz as questões de uma prova."""

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from rag_concursos.material.models import Question
from rag_concursos.pdf_text import extract_pages
from rag_concursos.provas.config import ProvaConfig
from rag_concursos.provas.extrator import extrair_questoes
from rag_concursos.provas.gabarito import parse_gabarito


@dataclass
class ResumoProva:
    id: str
    total: int
    ok: int
    preliminar: int
    anulada: int
    incompleta: int
    motivos: dict[str, int] = field(default_factory=dict)


def _status(motivos: list[str], resposta: str | None, cfg: ProvaConfig) -> str:
    if motivos:
        return "incompleta"
    if resposta is None:
        return "anulada"
    return "preliminar" if cfg.gabarito_status == "preliminar" else "ok"


def _paginas(caminho: Path) -> list[str]:
    if not caminho.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {caminho}")
    return extract_pages(caminho)


def importar_prova(cfg: ProvaConfig, provas_dir: Path) -> tuple[list[Question], ResumoProva]:
    """Lê prova e gabarito de `provas_dir` e devolve as questões e o resumo."""
    paginas = _paginas(provas_dir / cfg.arquivo_prova)
    gabarito = parse_gabarito("\n".join(_paginas(provas_dir / cfg.arquivo_gabarito)),
                              cfg.bloco, cfg.questoes)
    brutas = extrair_questoes(paginas, cfg)
    if set(brutas) != set(range(1, cfg.questoes + 1)):
        faltam = sorted(set(range(1, cfg.questoes + 1)) - set(brutas))
        sobram = sorted(set(brutas) - set(range(1, cfg.questoes + 1)))
        raise ValueError(f"{cfg.id}: questões extraídas não conferem com 1..{cfg.questoes} "
                         f"(faltam {faltam}, sobram {sobram})")

    questoes: list[Question] = []
    motivos: Counter[str] = Counter()
    for n in sorted(brutas):
        b = brutas[n]
        resposta = gabarito[n]
        motivos.update(b.motivos_incompleta)
        questoes.append(Question(
            id=f"prv-{cfg.id}-{n:02d}", origem="prova", doc_id=None,
            banca=cfg.banca, orgao=cfg.orgao, ano=cfg.ano,
            enunciado=f"{b.texto_base}\n\n{b.enunciado}" if b.texto_base else b.enunciado,
            alternativas=b.alternativas, gabarito=resposta, comentario=None,
            status=_status(b.motivos_incompleta, resposta, cfg), trechos_fonte=[],
        ))
    contagem = Counter(q.status for q in questoes)
    resumo = ResumoProva(cfg.id, len(questoes), contagem["ok"], contagem["preliminar"],
                         contagem["anulada"], contagem["incompleta"], dict(motivos))
    return questoes, resumo
