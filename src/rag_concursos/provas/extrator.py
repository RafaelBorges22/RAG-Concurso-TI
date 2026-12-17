"""Extrator de questões: transforma o texto das páginas de uma prova em questões brutas."""

import re
import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from rag_concursos.provas.config import ProvaConfig

_FRONTEIRA = re.compile(
    r"^(Leia|Texto|TEXTO|Considere o texto|QUESTÕES DE|Língua|LÍNGUA|Conhecimentos|"
    r"CONHECIMENTOS|MÓDULO|Raciocínio|Legislação|Inglês|Read|"
    r"Para responder|READ|TEXT [IVX]+\b|Text for|PROVA DISCURSIVA|RACIOCÍNIO|LEGISLAÇÃO|"
    r"MATEMÁTICA)"
)
# Títulos de seção em caixa irregular (Vunesp: "LegisLação"), só como linha inteira.
_SECAO = re.compile(
    r"(conhecimentos (gerais|espec[íi]ficos|b[áa]sicos)|l[íi]ngua (portuguesa|inglesa)"
    r"|matem[áa]tica( e racioc[íi]nio l[óo]gico)?|racioc[íi]nio l[óo]gico|legisla[çc][ãa]o)",
    re.IGNORECASE,
)
_INTERVALO = re.compile(
    r"quest(?:[õo]es|ions)\s+(?:de\s+)?(\d{1,2})\s+(?:a|e|to)\s+(\d{1,2})", re.IGNORECASE
)
_FIGURA = re.compile(
    r"\b(figura|imagem|tira|tirinha|charge|cartum|quadrinhos?|gr[aá]fico|infogr[aá]fico"
    r"|ilustra[cç][aã]o|ilustrad[oa]|pe[cç]a (institucional|publicit[aá]ria)"
    r"|diagramas?|esquemas?|fluxogramas?"
    # tabela ausente: só quando aponta para algo fora do texto ("a tabela abaixo"), não a palavra solta
    r"|tabelas?\s+(?:\w+\s+){0,3}?(?:abaixo|a\s+seguir|seguintes?))\b",
    re.IGNORECASE,
)
_CITA_TEXTO = re.compile(
    r"\b(texto|trecho|linhas? \d+|tira|poema|excerto|fragmento)\b", re.IGNORECASE
)
# Folhas de rascunho: a linha inteira é ruído; colado no início de outra linha, só o prefixo.
_RASCUNHO = re.compile(r"rascunho|utilize es[st]e espaço para .*", re.IGNORECASE)
_PREFIXO_RASCUNHO = re.compile(r"^(?i:rascunho)(?=[\dA-ZÀ-Ý])")
_MIN_ENUNCIADO = 15
_MIN_TEXTO_BASE = 80  # menos que isso é só um título de seção ("LÍNGUA PORTUGUESA")
_JANELA = 10  # sem ordem sequencial, um número só vale até este salto além do maior já visto
_MIN_PAGINAS_CABECALHO = 3
_BORDA_TOPO = 4  # cabeçalhos repetidos só são procurados nestas primeiras linhas da página
_BORDA_BASE = 2  # ... e nestas últimas
# Alternativa N vezes maior que a mediana das outras: absorveu texto alheio (layout em colunas).
_ALTERNATIVA_DESPROPORCIONAL = 3
_MIN_ALTERNATIVA_DESPROPORCIONAL = 150


@dataclass
class QuestaoBruta:
    numero: int
    enunciado: str
    alternativas: dict[str, str]  # letra maiúscula -> texto
    texto_base: str | None
    motivos_incompleta: list[str] = field(default_factory=list)


def _descartavel(linha: str) -> bool:
    return (
        not linha
        or linha.startswith("pcimarkpci")
        or "www.pciconcursos.com.br" in linha
        or linha.startswith("=====PAGE")
        or _RASCUNHO.fullmatch(linha) is not None
    )


def _normalizar(linha: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\d", "", linha)).strip().lower()


def limpar_linhas(
    paginas: list[str], protegidas: tuple[re.Pattern[str], ...] = ()
) -> list[str]:
    """Junta as páginas em linhas, sem ruído (marca d'água, rodapé, rascunho, cabeçalhos).

    Cabeçalho repetido: linha das bordas da página (primeiras/últimas linhas) que, sem
    dígitos, aparece nas bordas de 3+ páginas. Linhas que casam algum padrão de
    `protegidas` (marcadores de questão, alternativas) nunca são cabeçalho.
    """
    por_pagina = [
        [
            l
            for l in (_PREFIXO_RASCUNHO.sub("", bruta.strip()) for bruta in pagina.splitlines())
            if not _descartavel(l)
        ]
        for pagina in paginas
    ]

    def bordas(linhas: list[str]) -> set[int]:
        return set(range(min(_BORDA_TOPO, len(linhas)))) | set(
            range(max(0, len(linhas) - _BORDA_BASE), len(linhas))
        )

    paginas_da_linha: dict[str, set[int]] = defaultdict(set)
    for i, linhas in enumerate(por_pagina):
        for j in bordas(linhas):
            paginas_da_linha[_normalizar(linhas[j])].add(i)

    def cabecalho(linha: str) -> bool:
        if any(p.search(linha) for p in protegidas):
            return False
        return len(paginas_da_linha.get(_normalizar(linha), ())) >= _MIN_PAGINAS_CABECALHO

    saida: list[str] = []
    for linhas in por_pagina:
        borda = bordas(linhas)
        saida.extend(l for j, l in enumerate(linhas) if not (j in borda and cabecalho(l)))
    return saida


@dataclass
class _EmMontagem:
    numero: int
    enunciado: list[str]
    alternativas: dict[str, list[str]] = field(default_factory=dict)
    aberta: str | None = None  # letra da alternativa em curso
    letra_repetida: bool = False  # alternativas de outra questão vieram parar aqui


def _texto(linhas: list[str]) -> str:
    return re.sub(r"\s+", " ", " ".join(linhas)).strip()


def _fronteira(linha: str) -> bool:
    return bool(_FRONTEIRA.match(linha) or _SECAO.fullmatch(linha))


def _base_inicial(linhas: list[str]) -> list[str]:
    """Antes da 1ª questão: só a partir da última linha de fronteira (descarta a capa)."""
    inicios = [i for i, l in enumerate(linhas) if _fronteira(l)]
    return linhas[inicios[-1]:] if inicios else []


def _distribuir_base(
    linhas: list[str], proxima: int, bases: dict[int, str], iniciadas: set[int]
) -> None:
    """Anexa o preâmbulo como texto-base da próxima questão ou do intervalo declarado.

    Se alguma questão do intervalo já apareceu antes do preâmbulo, a ordem de leitura foi
    trocada pelo layout em colunas e o pedaço lido pode não ser o texto inteiro: nenhuma
    questão do intervalo recebe o texto.
    """
    texto = "\n".join(linhas)
    if len(texto) < _MIN_TEXTO_BASE:
        return
    intervalo = _INTERVALO.search(texto)
    alvos = range(int(intervalo.group(1)), int(intervalo.group(2)) + 1) if intervalo else [proxima]
    if any(n in iniciadas for n in alvos):
        return
    for n in alvos:
        bases.setdefault(n, texto)


def _desproporcional(alternativas: dict[str, str]) -> bool:
    for letra, texto in alternativas.items():
        outras = [len(t) for l, t in alternativas.items() if l != letra]
        if (
            outras
            and len(texto) > _MIN_ALTERNATIVA_DESPROPORCIONAL
            and len(texto) > _ALTERNATIVA_DESPROPORCIONAL * statistics.median(outras)
        ):
            return True
    return False


def _motivos(q: QuestaoBruta, cfg: ProvaConfig, letra_repetida: bool) -> list[str]:
    motivos = []
    esperadas = list("ABCDE"[: cfg.alternativas])
    if (
        letra_repetida
        or sorted(q.alternativas) != esperadas
        or not all(q.alternativas.values())
        or _desproporcional(q.alternativas)
    ):
        motivos.append("alternativas")
    tudo = "\n".join([q.enunciado, q.texto_base or "", *q.alternativas.values()])
    if _FIGURA.search(tudo):
        motivos.append("figura")
    if q.texto_base is None and _CITA_TEXTO.search(q.enunciado):
        motivos.append("texto-base")
    if len(q.enunciado) < _MIN_ENUNCIADO:
        motivos.append("vazia")
    return motivos


def extrair_questoes(paginas: list[str], cfg: ProvaConfig) -> dict[int, QuestaoBruta]:
    """Separa as questões de uma prova; {número: QuestaoBruta}."""
    marcador = re.compile(cfg.marcador)
    alternativa = re.compile(cfg.alternativa)
    montagem: dict[int, _EmMontagem] = {}
    bases: dict[int, str] = {}
    atual: _EmMontagem | None = None
    preambulo: list[str] = []  # antes da 1ª questão ou depois de uma linha de fronteira
    em_preambulo = True

    def valido(n: int) -> bool:
        if cfg.sequencial:
            return n == atual.numero + 1 if atual else n == 1
        maior = max(montagem, default=0)
        return n not in montagem and 1 <= n <= min(cfg.questoes, maior + _JANELA)

    for linha in limpar_linhas(paginas, protegidas=(marcador, alternativa)):
        m = marcador.match(linha)
        if m and valido(int(m.group(1))):
            n = int(m.group(1))
            inicial = preambulo if atual else _base_inicial(preambulo)
            _distribuir_base(inicial, n, bases, set(montagem))
            preambulo, em_preambulo = [], False
            resto = linha[m.end():].strip()
            atual = montagem[n] = _EmMontagem(n, [resto] if resto else [])
            continue
        if atual is None or em_preambulo:
            preambulo.append(linha)
            continue
        a = alternativa.match(linha)
        if a:
            letra = a.group(1).upper()
            atual.letra_repetida |= letra in atual.alternativas
            atual.alternativas[letra] = [a.group(2).strip()] if a.group(2).strip() else []
            atual.aberta = letra
        elif atual.aberta and _fronteira(linha):
            preambulo, em_preambulo = [linha], True
        elif atual.aberta:
            atual.alternativas[atual.aberta].append(linha)
        else:
            atual.enunciado.append(linha)

    questoes: dict[int, QuestaoBruta] = {}
    for n in sorted(montagem):
        r = montagem[n]
        q = QuestaoBruta(
            numero=n,
            enunciado=_texto(r.enunciado),
            alternativas={l: _texto(t) for l, t in r.alternativas.items()},
            texto_base=bases.get(n),
        )
        q.motivos_incompleta = _motivos(q, cfg, r.letra_repetida)
        questoes[n] = q
    return questoes
