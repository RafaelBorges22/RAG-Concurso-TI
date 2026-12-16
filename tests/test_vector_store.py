import numpy as np

from rag_concursos.index.vector_store import VectorIndex


def test_search_allowed_without_add_e_roundtrip(tmp_path):
    v = np.eye(3, dtype=np.float32)
    idx = VectorIndex(["a", "b", "c"], v)
    assert idx.search(v[1], 1)[0][0] == "b"
    assert idx.search(v[1], 1, allowed={"a", "c"})[0][0] in {"a", "c"}
    idx2 = idx.without({"b"}).add(["d"], v[1:2])
    idx2.save(tmp_path, "fake")
    loaded, modelo = VectorIndex.load(tmp_path)
    assert modelo == "fake" and loaded.search(v[1], 1)[0][0] == "d"
    assert VectorIndex.load(tmp_path / "nada") is None


def test_indice_vazio():
    idx = VectorIndex([], np.zeros((0, 3), np.float32))
    assert idx.search(np.ones(3, np.float32), 5) == []
    assert idx.add(["a"], np.eye(3, dtype=np.float32)[:1]).ids == ["a"]
