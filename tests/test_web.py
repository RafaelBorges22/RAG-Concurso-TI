"""SPA servida pelo FastAPI: `index.html` no fallback, `/assets` estático e `/api` intocada."""

import pytest
from conftest import FakeEmbedder, FakeLLM
from fastapi.testclient import TestClient

from rag_concursos.api.app import create_app


def _web_dir(tmp_path):
    web = tmp_path / "dist"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text('<!doctype html><html><body><div id="root"></div></body></html>',
                                    encoding="utf-8")
    (web / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")
    return web


def _cliente(settings) -> TestClient:
    app = create_app(settings, embedder_factory=lambda s: FakeEmbedder(), llm_factory=lambda s: FakeLLM([]))
    return TestClient(app)


@pytest.fixture
def cliente(settings, tmp_path) -> TestClient:
    return _cliente(settings.model_copy(update={"web_dir": _web_dir(tmp_path)}))


def test_raiz_e_rotas_da_spa_devolvem_index(cliente):
    for caminho in ("/", "/simulado/12", "/desempenho"):
        r = cliente.get(caminho)
        assert r.status_code == 200, caminho
        assert r.headers["content-type"].startswith("text/html")
        assert 'id="root"' in r.text


def test_assets_servidos(cliente):
    r = cliente.get("/assets/app.js")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]


def test_asset_inexistente_404(cliente):
    assert cliente.get("/assets/nao.js").status_code == 404


def test_api_desconhecida_json_404(cliente):
    for r in (cliente.get("/api/nao-existe"), cliente.post("/api/nao-existe"), cliente.get("/api")):
        assert r.status_code == 404
        assert r.headers["content-type"].startswith("application/json")
        assert r.json()["detail"]


def test_api_inalterada(cliente):
    assert cliente.get("/api/filtros").status_code == 200


def test_sem_build_503(settings, tmp_path):
    cliente = _cliente(settings.model_copy(update={"web_dir": tmp_path / "nao-existe"}))
    r = cliente.get("/")
    assert r.status_code == 503
    assert r.headers["content-type"].startswith("text/plain")
    assert "npm run build" in r.text
    assert cliente.get("/assets/x.js").status_code == 404
    assert cliente.get("/api/filtros").status_code == 200
