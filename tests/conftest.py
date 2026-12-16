from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def docs_dir() -> Path:
    return ROOT / "Documents"


class FakeEmbedder:
    """Saco-de-palavras com hashing: determinístico, sem baixar modelo."""

    nome = "fake"
    dim = 64

    def _vec(self, text: str):
        import zlib

        import numpy as np

        from rag_concursos.index.bm25 import tokenize

        v = np.zeros(self.dim, dtype=np.float32)
        for tok in tokenize(text):
            v[zlib.crc32(tok.encode()) % self.dim] += 1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def embed_passages(self, texts):
        import numpy as np

        return np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dim), np.float32)

    def embed_query(self, text):
        return self._vec(text)


@pytest.fixture
def fake_embedder() -> FakeEmbedder:
    return FakeEmbedder()
