"""Trechos do material que apoiam a correção de uma questão (sem LLM: só a busca híbrida)."""

from rag_concursos.avaliacao import consulta_da_questao
from rag_concursos.index.hybrid import Hit, HybridRetriever
from rag_concursos.material.models import Question

DOC_SEM_TRECHO = 24


def trechos_de_apoio(q: Question, retriever: HybridRetriever | None, k: int = 2) -> list[Hit]:
    """Busca os trechos do próprio DOC da questão; nada para "Geral", DOC 24 ou sem índice."""
    if retriever is None or q.doc_id is None or q.doc_id == DOC_SEM_TRECHO:
        return []
    return retriever.search(consulta_da_questao(q), k=k, doc_ids=[q.doc_id])
