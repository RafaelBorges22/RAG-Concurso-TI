"""Formatos de entrada e saída da API (contrato do front-end)."""

from pydantic import BaseModel, Field

from rag_concursos.estudo.selecao import MAX_QUANTIDADE

# --- Entrada ---


class NovoSimulado(BaseModel):
    """Listas vazias valem como "sem filtro" (iguais a omitir o campo)."""

    doc_ids: list[int] | None = None
    bancas: list[str] | None = None
    origens: list[str] | None = None
    quantidade: int = Field(10, ge=1, le=MAX_QUANTIDADE)
    distribuicao_real: bool = False
    somente_revisao: bool = False


class NovaResposta(BaseModel):
    questao_id: str
    alternativa: str
    simulado_id: int | None = None


class NovaPergunta(BaseModel):
    pergunta: str = Field(min_length=1)
    doc_ids: list[int] | None = None
    secoes: list[str] | None = None


# --- Saída ---


class TemaFiltro(BaseModel):
    doc_id: int
    tema: str
    prioridade: str | None  # só a letra (A/B/M), como em `/api/desempenho`
    questoes: int


class Filtros(BaseModel):
    temas: list[TemaFiltro]
    bancas: list[str]
    origens: list[str]
    sem_tema: int


class QuestaoPublica(BaseModel):
    """Questão sem gabarito e sem comentário: estes só saem em `Resultado`, depois de respondida."""

    id: str
    origem: str
    status: str
    banca: str | None
    orgao: str | None
    ano: str | None
    doc_id: int | None
    tema: str
    enunciado: str
    alternativas: dict[str, str]


class Trecho(BaseModel):
    fonte: str
    texto: str


class Resultado(BaseModel):
    questao_id: str
    alternativa: str
    correta: bool
    gabarito: str | None  # None se a questão virou incompleta depois de respondida
    comentario: str | None
    status: str
    em_revisao: bool
    acertos_seguidos: int
    trechos: list[Trecho]


class QuestaoDoSimulado(QuestaoPublica):
    ordem: int
    resposta: Resultado | None


class Simulado(BaseModel):
    id: int
    criado_em: str
    filtros: dict
    solicitadas: int
    questoes: list[QuestaoDoSimulado]
    indisponiveis: list[str]


class QuestaoEmRevisao(QuestaoPublica):
    acertos_seguidos: int
    ultima_tentativa: str


class Revisao(BaseModel):
    questoes: list[QuestaoEmRevisao]


class LinhaTema(BaseModel):
    doc_id: int | None
    tema: str
    prioridade: str | None
    respondidas: int
    acertos: int
    taxa: float | None


class LinhaBanca(BaseModel):
    banca: str
    respondidas: int
    acertos: int
    taxa: float | None


class LinhaSimulado(BaseModel):
    id: int
    criado_em: str
    total: int
    respondidas: int
    acertos: int
    taxa: float | None


class ItemFoco(BaseModel):
    doc_id: int
    tema: str
    prioridade: str
    respondidas: int
    taxa: float
    score: float


class Desempenho(BaseModel):
    respondidas: int
    acertos: int
    por_tema: list[LinhaTema]
    por_banca: list[LinhaBanca]
    historico: list[LinhaSimulado]
    foco: list[ItemFoco]
    nao_praticados: list[LinhaTema]


class Citacao(BaseModel):
    n: int
    fonte: str
    doc_id: int
    tema: str


class RespostaPergunta(BaseModel):
    texto: str
    recusou: bool
    sem_citacao: bool
    citacoes: list[Citacao]


class Provedor(BaseModel):
    nome: str
    modelo_padrao: str | None


class Config(BaseModel):
    modo_publico: bool
    aceita_contribuicoes: bool
    provedores: list[Provedor]
    # Site público com chave do dono: sem chave própria, o visitante usa essa até a cota acabar.
    chave_do_site: bool = False
    # Link do formulário externo de contribuição (Google Forms), ou null.
    formulario_contribuicao: str | None = None


class Recebido(BaseModel):
    recebido: bool
