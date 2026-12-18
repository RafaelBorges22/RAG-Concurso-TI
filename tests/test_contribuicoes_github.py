"""Abertura do PR no repositório de contribuições (API do GitHub simulada com httpx.MockTransport)."""

import base64
import json
from datetime import datetime, timezone

import httpx
import pytest

from rag_concursos.contribuicoes.envio import montar_envio
from rag_concursos.contribuicoes.github import FalhaGitHub, abrir_pr

TOKEN = "github_pat_SEGREDO_123"
REPO = "dono/contribuicoes"


def _envio():
    return montar_envio(titulo="GitOps", autor_ou_fonte="Fulana", link="", licenca="", observacao="",
                        enviado_por="", declaracao_direitos=True, texto="Texto.", nome_arquivo=None, arquivo=None,
                        agora=datetime(2026, 12, 18, tzinfo=timezone.utc))


def _cliente(chamadas, falhar_em=None):
    def responder(req: httpx.Request) -> httpx.Response:
        chamadas.append(req)
        rota = f"{req.method} {req.url.path}"
        if falhar_em and falhar_em in rota:
            return httpx.Response(401, json={"message": "Bad credentials"})
        if rota == f"GET /repos/{REPO}":
            return httpx.Response(200, json={"default_branch": "main"})
        if rota == f"GET /repos/{REPO}/git/ref/heads/main":
            return httpx.Response(200, json={"object": {"sha": "abc123"}})
        if rota == f"POST /repos/{REPO}/git/refs":
            return httpx.Response(201, json={})
        if req.method == "PUT" and "/contents/" in rota:
            return httpx.Response(201, json={})
        if rota == f"POST /repos/{REPO}/pulls":
            return httpx.Response(201, json={"number": 7})
        return httpx.Response(404, json={})
    return httpx.Client(transport=httpx.MockTransport(responder), base_url="https://api.github.com")


def test_abre_pr_com_branch_arquivos_e_titulo():
    chamadas: list[httpx.Request] = []
    e = _envio()
    assert abrir_pr(e, REPO, TOKEN, _cliente(chamadas)) == 7
    assert all(c.headers["Authorization"] == f"Bearer {TOKEN}" for c in chamadas)
    ref = json.loads(next(c for c in chamadas if c.url.path.endswith("/git/refs")).content)
    assert ref == {"ref": f"refs/heads/contribuicao/{e.id}", "sha": "abc123"}
    puts = [c for c in chamadas if c.method == "PUT"]
    assert sorted(c.url.path.rsplit("/contents/", 1)[1] for c in puts) == [
        f"contribuicoes/{e.id}/conteudo.md", f"contribuicoes/{e.id}/meta.yaml"]
    corpo_put = json.loads(puts[0].content)
    assert corpo_put["branch"] == f"contribuicao/{e.id}" and base64.b64decode(corpo_put["content"])
    pr = json.loads(chamadas[-1].content)
    assert pr["title"] == "Contribuição: GitOps" and pr["head"] == f"contribuicao/{e.id}" and pr["base"] == "main"


def test_falha_do_github_nao_expoe_o_token():
    with pytest.raises(FalhaGitHub) as erro:
        abrir_pr(_envio(), REPO, TOKEN, _cliente([], falhar_em="git/refs"))
    assert TOKEN not in str(erro.value) and "401" in str(erro.value)


def test_rede_fora_vira_falha_github():
    def quebrar(req):
        raise httpx.ConnectError("sem rede", request=req)
    http = httpx.Client(transport=httpx.MockTransport(quebrar), base_url="https://api.github.com")
    with pytest.raises(FalhaGitHub):
        abrir_pr(_envio(), REPO, TOKEN, http)


def test_prazo_total_estourado_vira_falha():
    with pytest.raises(FalhaGitHub, match="demorou"):
        abrir_pr(_envio(), REPO, TOKEN, _cliente([]), prazo_s=0)
