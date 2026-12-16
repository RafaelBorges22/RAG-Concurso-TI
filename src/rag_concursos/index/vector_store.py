"""Índice vetorial em memória (NumPy), salvo em arquivo. Busca por força bruta."""

import json
from pathlib import Path

import numpy as np


class VectorIndex:
    def __init__(self, ids: list[str], vectors: np.ndarray):
        if len(ids) != len(vectors):
            raise ValueError("ids e vetores com tamanhos diferentes")
        self.ids = list(ids)
        self.vectors = np.asarray(vectors, dtype=np.float32)

    def search(self, query: np.ndarray, k: int, allowed: set[str] | None = None) -> list[tuple[str, float]]:
        if not self.ids:
            return []
        scores = self.vectors @ np.asarray(query, dtype=np.float32)
        order = np.argsort(-scores)
        result = []
        for i in order:
            if allowed is None or self.ids[i] in allowed:
                result.append((self.ids[i], float(scores[i])))
                if len(result) == k:
                    break
        return result

    def without(self, ids: set[str]) -> "VectorIndex":
        keep = [i for i, x in enumerate(self.ids) if x not in ids]
        return VectorIndex([self.ids[i] for i in keep], self.vectors[keep])

    def add(self, ids: list[str], vectors: np.ndarray) -> "VectorIndex":
        vectors = np.asarray(vectors, dtype=np.float32)
        if not self.ids:
            return VectorIndex(ids, vectors)
        return VectorIndex(self.ids + list(ids), np.vstack([self.vectors, vectors]))

    def save(self, dir: Path, modelo: str) -> None:
        dir = Path(dir)
        dir.mkdir(parents=True, exist_ok=True)
        np.save(dir / "vectors.npy", self.vectors)
        (dir / "ids.json").write_text(json.dumps(self.ids), encoding="utf-8")
        dim = int(self.vectors.shape[1]) if self.vectors.ndim == 2 else 0
        (dir / "meta.json").write_text(json.dumps({"modelo": modelo, "dim": dim}), encoding="utf-8")

    @staticmethod
    def load(dir: Path) -> "tuple[VectorIndex, str] | None":
        dir = Path(dir)
        if not (dir / "meta.json").exists():
            return None
        meta = json.loads((dir / "meta.json").read_text(encoding="utf-8"))
        ids = json.loads((dir / "ids.json").read_text(encoding="utf-8"))
        return VectorIndex(ids, np.load(dir / "vectors.npy")), meta["modelo"]
