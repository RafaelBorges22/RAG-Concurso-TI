"""Busca por palavra-chave (BM25) com normalização de acentos e caixa."""

import re
import unicodedata

from rank_bm25 import BM25Okapi

_STOPWORDS = {
    "a", "o", "e", "de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas", "entre", "para",
    "por", "com", "um", "uma", "que", "qual", "quais", "os", "as", "ao", "aos", "se", "ou", "como",
    "sao", "eh", "ser", "mais", "sobre",
}


def tokenize(text: str) -> list[str]:
    sem_acento = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return [t for t in re.findall(r"\w+", sem_acento) if t not in _STOPWORDS]


class BM25Index:
    def __init__(self, items: list[tuple[str, str]]):
        self.ids = [i for i, _ in items]
        corpus = [tokenize(t) for _, t in items]
        self._bm25 = BM25Okapi(corpus) if corpus else None

    def search(self, query: str, k: int, allowed: set[str] | None = None) -> list[tuple[str, float]]:
        tokens = tokenize(query)
        if self._bm25 is None or not tokens:
            return []
        scores = self._bm25.get_scores(tokens)
        ranked = sorted(
            ((self.ids[i], float(s)) for i, s in enumerate(scores)
             if s > 0 and (allowed is None or self.ids[i] in allowed)),
            key=lambda x: -x[1],
        )
        return ranked[:k]
