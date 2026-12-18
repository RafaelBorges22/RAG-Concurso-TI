"""Tipos do material de estudo: documentos, seções, trechos e questões."""

from dataclasses import dataclass, field

SECOES: tuple[str, ...] = (
    "Mapa do tema",
    "Teoria essencial",
    "Tabelas de comparação",
    "Pegadinhas de banca",
    "Questões inéditas",
    "Resumo de revisão",
    "Checklist",
)


@dataclass(frozen=True)
class DocMeta:
    doc_id: int
    tema: str
    prioridade: str  # "A" | "B" | "M"
    questoes_levantamento: int | None
    arquivo: str


@dataclass(frozen=True)
class Line:
    pagina: int
    texto: str


@dataclass
class Section:
    numero: int  # 0 = Introdução (texto antes de "1. Mapa do tema")
    nome: str
    linhas: list[Line] = field(default_factory=list)


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_id: int
    tema: str
    prioridade: str
    secao: str
    pagina_inicial: int
    pagina_final: int
    texto: str


@dataclass(frozen=True)
class Question:
    id: str
    origem: str  # "prova" | "material" | "ia"
    doc_id: int | None
    banca: str | None
    orgao: str | None
    ano: str | None
    enunciado: str
    alternativas: dict[str, str]
    gabarito: str | None
    comentario: str | None
    status: str  # "ok" | "preliminar" | "anulada" | "incompleta"
    trechos_fonte: list[str]


ID_CONTRIBUICAO_MIN = 1000  # doc_id das contribuições de visitantes; os DOCs do material vão de 1 a 99


def format_fonte(doc_id: int, secao: str, pagina_inicial: int, pagina_final: int) -> str:
    """Ex.: 'DOC 08, p. 12, Teoria essencial' ou 'DOC 08, p. 12–13, Teoria essencial'.

    Contribuição: '<título> (<autor>), p. 4'; TXT/MD não têm página (0) e saem só com '<título> (<autor>)'.
    """
    paginas = str(pagina_inicial) if pagina_inicial == pagina_final else f"{pagina_inicial}–{pagina_final}"
    if doc_id >= ID_CONTRIBUICAO_MIN:
        return secao if pagina_inicial == 0 else f"{secao}, p. {paginas}"
    return f"DOC {doc_id:02d}, p. {paginas}, {secao}"
