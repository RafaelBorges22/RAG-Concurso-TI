"""Abre o PR de uma contribuição no repositório privado, pela API REST do GitHub."""

import base64
import time

import httpx

from rag_concursos.contribuicoes.envio import Envio, corpo_do_pr, meta_yaml


class FalhaGitHub(Exception):
    """Falha ao falar com o GitHub. A mensagem nunca contém o token."""


def abrir_pr(envio: Envio, repo: str, token: str, http: httpx.Client, prazo_s: float = 45) -> int:
    """Cria a branch `contribuicao/<id>`, grava `contribuicoes/<id>/` e abre o PR. Devolve o número do PR.

    `prazo_s` é o tempo total para as cinco chamadas: o GitHub lento não segura o servidor por minutos.
    """
    fim = time.monotonic() + prazo_s
    cabecalhos = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                  "X-GitHub-Api-Version": "2022-11-28"}

    def chamar(etapa: str, metodo: str, caminho: str, corpo: dict | None = None) -> dict:
        if time.monotonic() >= fim:
            raise FalhaGitHub(f"o GitHub demorou demais (parou antes de {etapa})")
        try:
            r = http.request(metodo, f"https://api.github.com/repos/{repo}{caminho}", headers=cabecalhos, json=corpo)
        except httpx.HTTPError as e:
            raise FalhaGitHub(f"sem resposta do GitHub em {etapa} ({type(e).__name__})") from None
        if r.status_code >= 300:
            raise FalhaGitHub(f"GitHub respondeu {r.status_code} em {etapa}")
        try:
            return r.json() if r.content else {}
        except ValueError:
            raise FalhaGitHub(f"resposta inválida do GitHub em {etapa}") from None

    branch = f"contribuicao/{envio.id}"
    try:
        padrao = chamar("ler o repositório", "GET", "")["default_branch"]
        sha = chamar("ler a branch padrão", "GET", f"/git/ref/heads/{padrao}")["object"]["sha"]
    except (KeyError, TypeError):
        raise FalhaGitHub("resposta inesperada do GitHub ao ler o repositório") from None
    chamar("criar a branch", "POST", "/git/refs", {"ref": f"refs/heads/{branch}", "sha": sha})
    arquivos = {"meta.yaml": meta_yaml(envio).encode("utf-8"), envio.nome_conteudo: envio.conteudo}
    for nome, dados in arquivos.items():
        chamar(f"gravar {nome}", "PUT", f"/contents/contribuicoes/{envio.id}/{nome}",
               {"message": f"Contribuição {envio.id}: {nome}", "branch": branch,
                "content": base64.b64encode(dados).decode("ascii")})
    pr = chamar("abrir o PR", "POST", "/pulls",
                {"title": f"Contribuição: {envio.titulo}", "head": branch, "base": padrao,
                 "body": corpo_do_pr(envio)})
    return int(pr["number"])
