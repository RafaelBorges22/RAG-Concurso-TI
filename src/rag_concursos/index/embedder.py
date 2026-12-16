"""Modelos de embeddings. O E5 roda localmente na CPU."""

from typing import Protocol

import numpy as np


class Embedder(Protocol):
    nome: str

    def embed_passages(self, texts: list[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray: ...


class E5Embedder:
    """Família multilingual-e5: exige os prefixos 'passage: ' e 'query: '."""

    def __init__(self, model_name: str):
        self.nome = model_name
        self._model = None

    def _get(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.nome, device="cpu")
        return self._model

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self._get().encode(
            [f"passage: {t}" for t in texts], batch_size=32, normalize_embeddings=True,
            convert_to_numpy=True, show_progress_bar=len(texts) > 64,
        ).astype(np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        return self._get().encode(
            f"query: {text}", normalize_embeddings=True, convert_to_numpy=True,
        ).astype(np.float32)
