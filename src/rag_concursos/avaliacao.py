"""Avaliação do RAG: recuperação@k e acerto de múltipla escolha com e sem trechos recuperados."""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from rag_concursos.storage.db import Conexao
from rag_concursos.answer import build_user_prompt
from rag_concursos.index.hybrid import Hit, HybridRetriever
from rag_concursos.llm.client import LLMClient, LLMUnavailable
from rag_concursos.material.models import Question
from rag_concursos.storage import db

MAX_CONSULTA = 2000
DOC_LEGISLACAO = 24
CONJUNTOS = ("prova", "material")
SYSTEM_LETRA = (
    "Você resolve questões de múltipla escolha de concursos de TI. "
    "Se forem fornecidos trechos do material de estudo, use-os como apoio. "
    "Responda só com a letra da alternativa correta."
)
AVISO_IN_SAMPLE = ("Avaliação in-sample: o material de estudo foi escrito a partir destas mesmas provas, "
                   "então estes números tendem a ser otimistas e não medem generalização para provas novas.")
AVISO_FALLBACK = "Com fallback entre provedores, as respostas podem vir de mais de um dos modelos listados."
# Letra da resposta, em ordem de precedência (ver `extrair_letra`).
_SO_LETRA = re.compile(r"\(?([A-E])\)?[.)]?", re.IGNORECASE)
_EXPLICITA = re.compile(r"(letra|alternativa|resposta|gabarito)\s*(correta\s*)?(é\s*)?[:\-]?\s*\(?([A-E])\)?\b",
                        re.IGNORECASE)
_INICIAL = re.compile(r"\(?([A-E])\)?(?:[.):\-–]|\s*$)", re.MULTILINE)
_ISOLADA = re.compile(r"\b([A-E])\b")
_ARTIGO = re.compile(r"\s+\w")


@dataclass
class RelatorioAvaliacao:
    modelo: str
    modelo_embeddings: str
    k: int
    recuperacao: dict[str, dict[str, tuple[int, int]]] = field(default_factory=dict)  # conj -> com/sem -> (acertos, n)
    acerto: dict[str, dict] = field(default_factory=dict)  # conj -> {"geral": {...}, "bancas": {banca: {...}}}
    erros: dict[str, list[str]] = field(default_factory=dict)  # conj -> ids errados com RAG
    avaliadas: int = 0
    total: int = 0
    interrompido: bool = False
    motivo: str | None = None
    limite: int | None = None
    disponiveis: dict[str, int] = field(default_factory=dict)  # conj -> questões antes do --limite
    selecionadas: dict[str, int] = field(default_factory=dict)  # conj -> questões depois do --limite


def consulta_da_questao(q: Question) -> str:
    alts = "\n".join(f"{letra}) {texto}" for letra, texto in q.alternativas.items())
    return f"{q.enunciado}\n{alts}"[:MAX_CONSULTA]


def montar_prompt_letra(q: Question, hits: list[Hit] | None) -> str:
    alts = "\n".join(f"{letra}) {texto}" for letra, texto in q.alternativas.items())
    pergunta = (f"{q.enunciado}\n\n{alts}\n\n"
                "Responda só com a letra da alternativa correta.")
    return build_user_prompt(pergunta, hits) if hits else pergunta


def extrair_letra(resposta: str, q: Question) -> str | None:
    """Letra escolhida na resposta do LLM, só entre as alternativas da questão; None se não houver.

    Precedência: 1) a resposta inteira é uma letra ("b", "(C)", "D."); 2) padrão explícito, 1ª ocorrência
    ("Letra B", "Resposta: (C)", "alternativa correta é D"); 3) letra no início ("C) porque..."); 4) a última
    letra maiúscula isolada.
    """
    validas = {letra.upper() for letra in q.alternativas}
    texto = resposta.strip()
    if (m := _SO_LETRA.fullmatch(texto)) and m.group(1).upper() in validas:
        return m.group(1).upper()
    for m in _EXPLICITA.finditer(texto):
        letra = m.group(4)
        # "a resposta é a letra B": um "a"/"e" minúsculo seguido de palavra é artigo/conjunção, não a letra
        if letra.islower() and _ARTIGO.match(texto, m.end()):
            continue
        if letra.upper() in validas:
            return letra.upper()
    if (m := _INICIAL.match(texto)) and m.group(1) in validas:
        return m.group(1)
    letras = [x for x in _ISOLADA.findall(texto) if x in validas]
    return letras[-1] if letras else None


def acertou(letra: str | None, q: Question) -> bool:
    return letra is not None and q.gabarito is not None and letra.upper() == q.gabarito.upper()


def responder_letra(q: Question, llm: LLMClient, hits: list[Hit] | None) -> str | None:
    return extrair_letra(llm.complete(SYSTEM_LETRA, montar_prompt_letra(q, hits)), q)


def _chave(modo: str, questao_id: str, modelo: str, prompt: str) -> str:
    """Chave do cache: o que foi de fato perguntado (mudou retriever, índice ou questão → pergunta de novo)."""
    h_prompt = hashlib.sha256(f"{SYSTEM_LETRA}\n{prompt}".encode()).hexdigest()
    return hashlib.sha256(f"{modo}|{questao_id}|{modelo}|{h_prompt}".encode()).hexdigest()


def _conjuntos(conn: Conexao) -> dict[str, list[Question]]:
    provas = [q for q in db.load_questions(conn, "prova") if q.status in ("ok", "preliminar") and q.gabarito]
    materiais = [q for q in db.load_questions(conn, "material") if q.status == "ok" and q.gabarito]
    return {"prova": provas, "material": materiais}


def _taxa(pares: list[tuple[bool, ...]], i: int) -> int:
    return sum(p[i] for p in pares)


def avaliar(conn: Conexao, retriever: HybridRetriever, llm: LLMClient, modelo: str,
            k: int = 5, limite: int | None = None,
            progresso: Callable[[int, int], None] | None = None,
            modelo_embeddings: str = "") -> RelatorioAvaliacao:
    r = RelatorioAvaliacao(modelo, modelo_embeddings, k, limite=limite)
    todos = _conjuntos(conn)
    conjuntos = {nome: qs if limite is None else qs[:max(limite, 0)] for nome, qs in todos.items()}
    r.disponiveis = {nome: len(qs) for nome, qs in todos.items()}
    r.selecionadas = {nome: len(qs) for nome, qs in conjuntos.items()}
    r.total = sum(len(qs) for qs in conjuntos.values())
    feitas = 0
    for nome, qs in conjuntos.items():
        achou_doc: list[tuple[int, bool]] = []
        bancas: dict[str, list[tuple[bool, bool]]] = {}
        r.erros[nome] = []
        for q in qs:
            hits = retriever.search(consulta_da_questao(q), k)
            if q.doc_id is not None:
                achou_doc.append((q.doc_id, any(h.chunk.doc_id == q.doc_id for h in hits)))
            respostas: dict[str, str | None] = {}
            for modo in ("rag", "semrag"):
                prompt = montar_prompt_letra(q, hits if modo == "rag" else None)
                chave = _chave(modo, q.id, modelo, prompt)
                if (bruta := db.lote_get(conn, chave)) is None:
                    if r.interrompido:
                        break
                    try:
                        bruta = llm.complete(SYSTEM_LETRA, prompt)
                    except LLMUnavailable as e:
                        r.interrompido, r.motivo = True, f"{q.id}: {e}"
                        break
                    db.lote_put(conn, chave, bruta)  # resposta bruta: a letra é extraída na leitura
                respostas[modo] = extrair_letra(bruta, q)
            if len(respostas) == 2:
                certo = {m: acertou(respostas[m], q) for m in respostas}
                bancas.setdefault(q.banca or "(sem banca)", []).append((certo["rag"], certo["semrag"]))
                r.avaliadas += 1
                if not certo["rag"]:
                    r.erros[nome].append(q.id)
            feitas += 1
            if progresso:
                progresso(feitas, r.total)
        sem24 = [achou for doc, achou in achou_doc if doc != DOC_LEGISLACAO]
        r.recuperacao[nome] = {"com": (sum(a for _, a in achou_doc), len(achou_doc)),
                               "sem": (sum(sem24), len(sem24))}
        todos = [p for ps in bancas.values() for p in ps]
        r.acerto[nome] = {"geral": _resumo(todos), "bancas": {b: _resumo(ps) for b, ps in sorted(bancas.items())}}
    return r


def _resumo(pares: list[tuple[bool, bool]]) -> dict[str, int]:
    return {"n": len(pares), "rag": _taxa(pares, 0), "semrag": _taxa(pares, 1)}


def _pct(a: int, n: int) -> str:
    return f"{100 * a / n:.1f}%" if n else "—"


def _frac(a: int, n: int) -> str:
    return f"{_pct(a, n)} ({a}/{n})"


def render_markdown(r: RelatorioAvaliacao, data: str) -> str:
    L = ["# Avaliação do RAG", "", f"Data: {data}", f"Modelo de LLM: {r.modelo or '—'}",
         f"Modelo de embeddings: {r.modelo_embeddings or '—'}", f"Trechos recuperados por questão (k): {r.k}", "",
         f"> {AVISO_IN_SAMPLE}", ""]
    if "," in r.modelo:
        L += [AVISO_FALLBACK, ""]
    if r.limite is not None and any(r.selecionadas.get(c, 0) < n for c, n in r.disponiveis.items()):
        por_conj = "; ".join(f"{c}: {r.selecionadas.get(c, 0)} de {n} disponíveis" for c, n in r.disponiveis.items())
        L += [f"**Amostra: primeiras {max(r.limite, 0)} questões por conjunto ({por_conj}).** "
              "Rode `rag avaliar` sem `--limite` para a avaliação completa.", ""]
    if r.interrompido:
        L += [f"**Avaliação parcial: {r.avaliadas} de {r.total} questões avaliadas (lote interrompido: cota do LLM "
              "atingida ou provedor indisponível).** Rode `rag avaliar` de novo para continuar.", ""]
    else:
        L += [f"Questões avaliadas: {r.avaliadas} de {r.total}.", ""]
    L += [f"## Recuperação@{r.k}", "",
          "Fração das questões com DOC conhecido cujo top-k contém um trecho daquele DOC (sem LLM).", "",
          "| Conjunto | Com DOC 24 | Sem DOC 24 |", "|---|---|---|"]
    for nome, rec in r.recuperacao.items():
        L.append(f"| {nome} | {_frac(*rec['com'])} | {_frac(*rec['sem'])} |")
    L += ["", "## Acerto de múltipla escolha", ""]
    for nome, ac in r.acerto.items():
        L += [f"### {nome}", "", "| Banca | N | Com RAG | Sem RAG |", "|---|---|---|---|"]
        linhas = [("Geral", ac["geral"])] + list(ac["bancas"].items())
        L += [f"| {b} | {d['n']} | {_frac(d['rag'], d['n'])} | {_frac(d['semrag'], d['n'])} |" for b, d in linhas]
        L.append("")
    L += ["## Erros com RAG", "", "Ids das questões respondidas errado (ou sem letra válida) com RAG.", ""]
    for nome, ids in r.erros.items():
        L.append(f"- **{nome}** ({len(ids)}): " + (", ".join(ids) if ids else "nenhum"))
    return "\n".join(L) + "\n"
