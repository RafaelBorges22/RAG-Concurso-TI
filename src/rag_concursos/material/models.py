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
