"""Validação de um envio de visitante e o que vai para o PR (meta.yaml e descrição)."""

import io
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

import yaml
from pypdf import PdfReader

from rag_concursos.contribuicoes.leitor import CAMPOS_META, MIN_CARACTERES_PDF
from rag_concursos.material.models import ID_CONTRIBUICAO_MIN

# 4 MB: no AWS Lambda a requisição inteira (arquivo em base64 + formulário) tem de caber em 6 MB.
LIMITE_ARQUIVO = 4 * 1024 * 1024
LIMITE_ANOTACAO = 20_000
LIMITE_CAMPO = 300
LIMITE_OBSERVACAO = 2_000
TRECHO_NO_PR = 3_000
MAX_PAGINAS_PDF = 500
MAX_TEXTO_PDF = 2_000_000  # caracteres extraídos; acima disso para de ler
_TROCAS_MD = str.maketrans({"`": "ʼ", "<": "‹", ">": "›", "[": "⁅", "]": "⁆", "\r": " ", "\n": " "})
_EXTENSOES = {".pdf": "conteudo.pdf", ".txt": "conteudo.txt", ".md": "conteudo.md", ".markdown": "conteudo.md"}


class EnvioInvalido(ValueError):
    """Mensagem pronta para mostrar ao visitante."""


@dataclass(frozen=True)
class Envio:
    id: int
    tipo: Literal["arquivo", "anotacao"]
    titulo: str
    autor_ou_fonte: str
    link: str
    licenca: str
    observacao: str
    enviado_por: str
    enviado_em: str
    nome_conteudo: str
    conteudo: bytes
    texto_extraido: str


def _campo(valor: str | None, nome: str, limite: int = LIMITE_CAMPO, obrigatorio: bool = False) -> str:
    v = " ".join((valor or "").split()) if limite == LIMITE_CAMPO else (valor or "").strip()
    if obrigatorio and not v:
        raise EnvioInvalido(f"Preencha o campo {nome}.")
    if len(v) > limite:
        raise EnvioInvalido(f"O campo {nome} passou de {limite} caracteres.")
    return v


def _texto_do_pdf(dados: bytes) -> str:
    try:
        leitor = PdfReader(io.BytesIO(dados))
        if len(leitor.pages) > MAX_PAGINAS_PDF:
            raise EnvioInvalido(f"O PDF tem mais de {MAX_PAGINAS_PDF} páginas.")
        paginas, total = [], 0
        for pagina in leitor.pages:
            paginas.append(pagina.extract_text() or "")
            total += len(paginas[-1])
            if total > MAX_TEXTO_PDF:
                break
    except EnvioInvalido:
        raise
    except Exception:  # PDF hostil pode quebrar o pypdf de muitos jeitos (IndexError, RecursionError...)
        raise EnvioInvalido("O arquivo não é um PDF válido.") from None
    texto = "\n".join(paginas).strip()
    if len(texto) < MIN_CARACTERES_PDF:
        raise EnvioInvalido("O PDF não tem texto que dê para ler (parece escaneado). Envie um PDF com texto.")
    return texto


def montar_envio(*, titulo: str, autor_ou_fonte: str, link: str, licenca: str, observacao: str,
                 enviado_por: str, declaracao_direitos: bool, texto: str | None, nome_arquivo: str | None,
                 arquivo: bytes | None, agora: datetime) -> Envio:
    """Valida tudo antes de abrir o PR; levanta `EnvioInvalido` com a explicação para o visitante."""
    tem_texto, tem_arquivo = bool(texto and texto.strip()), arquivo is not None
    if texto is not None and not texto.strip() and not tem_arquivo:
        raise EnvioInvalido("A anotação está vazia.")
    if tem_texto and tem_arquivo:
        raise EnvioInvalido("Envie um arquivo ou uma anotação, não os dois.")
    if not tem_texto and not tem_arquivo:
        raise EnvioInvalido("Envie um arquivo ou escreva uma anotação.")
    if not declaracao_direitos:
        raise EnvioInvalido("Confirme que você tem o direito de compartilhar este conteúdo.")
    titulo = _campo(titulo, "título", obrigatorio=True)
    autor = _campo(autor_ou_fonte, "autor ou fonte", obrigatorio=True)
    link = _campo(link, "link")
    if link and not link.lower().startswith(("http://", "https://")):
        raise EnvioInvalido("O link precisa começar com http:// ou https://.")

    if tem_texto:
        assert texto is not None
        if len(texto) > LIMITE_ANOTACAO:
            raise EnvioInvalido(f"A anotação passou de {LIMITE_ANOTACAO} caracteres.")
        tipo, nome_conteudo, conteudo, extraido = "anotacao", "conteudo.md", texto.encode("utf-8"), texto
    else:
        assert arquivo is not None
        extensao = "." + (nome_arquivo or "").rsplit(".", 1)[-1].lower() if "." in (nome_arquivo or "") else ""
        if extensao not in _EXTENSOES:
            raise EnvioInvalido("Formato não aceito: envie PDF, TXT ou Markdown.")
        if len(arquivo) > LIMITE_ARQUIVO:
            raise EnvioInvalido("O arquivo passou de 4 MB.")
        nome_conteudo = _EXTENSOES[extensao]
        if nome_conteudo == "conteudo.pdf":
            extraido = _texto_do_pdf(arquivo)
        else:
            extraido = arquivo.decode("utf-8", errors="replace")
            if not extraido.strip():
                raise EnvioInvalido("O arquivo está vazio.")
        tipo, conteudo = "arquivo", arquivo

    return Envio(id=max(int(agora.timestamp() * 1000), ID_CONTRIBUICAO_MIN), tipo=tipo, titulo=titulo,
                 autor_ou_fonte=autor, link=link, licenca=_campo(licenca, "licença"),
                 observacao=_campo(observacao, "observação", LIMITE_OBSERVACAO),
                 enviado_por=_campo(enviado_por, "nome"), enviado_em=agora.isoformat(timespec="seconds"),
                 nome_conteudo=nome_conteudo, conteudo=conteudo, texto_extraido=extraido)


def meta_yaml(e: Envio) -> str:
    valores = {"id": e.id, "tipo": e.tipo, "titulo": e.titulo, "autor_ou_fonte": e.autor_ou_fonte, "link": e.link,
               "licenca": e.licenca, "observacao": e.observacao, "enviado_por": e.enviado_por,
               "enviado_em": e.enviado_em, "declaracao_direitos": True}
    return yaml.safe_dump({c: valores[c] for c in CAMPOS_META}, allow_unicode=True, sort_keys=False)


def _literal(valor: str) -> str:
    """Campo do visitante como texto puro no PR: sem HTML, link, cabeçalho ou lista que esconda a revisão."""
    return f"`{valor.translate(_TROCAS_MD)}`" if valor else "—"


def corpo_do_pr(e: Envio) -> str:
    trecho = e.texto_extraido[:TRECHO_NO_PR]
    cortado = "\n\n_(texto cortado; o arquivo completo está no PR)_" if len(e.texto_extraido) > TRECHO_NO_PR else ""
    linhas = [
        f"**Título:** {_literal(e.titulo)}",
        f"**Autor ou fonte:** {_literal(e.autor_ou_fonte)}",
        f"**Tipo:** {'anotação' if e.tipo == 'anotacao' else 'arquivo'} (`{e.nome_conteudo}`)",
        f"**Link:** {_literal(e.link)}",
        f"**Licença:** {_literal(e.licenca)}",
        f"**Enviado por:** {_literal(e.enviado_por) if e.enviado_por else 'anônimo'} em {e.enviado_em}",
        f"**Observação:** {_literal(e.observacao)}",
        "",
        "### Conferência antes do merge",
        "- [ ] O conteúdo é útil para o estudo e está correto",
        "- [ ] Pode ser publicado (autoria própria, licença aberta ou permissão do autor)",
        "- [ ] Não tem dados pessoais nem conteúdo ofensivo",
        "",
        "Merge = entra na base na próxima atualização do site. Close = recusado.",
        "",
        "### Texto enviado",
        "",
        "```text",
        trecho.replace("```", "ʼʼʼ"),
        "```" + cortado,
    ]
    return "\n".join(linhas)
