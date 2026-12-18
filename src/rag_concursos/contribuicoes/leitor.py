"""Lê uma contribuição aprovada (`<id>/meta.yaml` + `conteudo.pdf|txt|md`) no formato que a ingestão usa."""

import hashlib
from pathlib import Path

import yaml
from pypdf.errors import PyPdfError

from rag_concursos.material.models import ID_CONTRIBUICAO_MIN, DocMeta, Line, Section
from rag_concursos.pdf_text import clean_page, extract_pages

CAMPOS_META = ("id", "tipo", "titulo", "autor_ou_fonte", "link", "licenca", "observacao", "enviado_por",
               "enviado_em", "declaracao_direitos")
EXTENSOES = (".pdf", ".txt", ".md")
MIN_CARACTERES_PDF = 200  # menos que isso = PDF escaneado ou vazio


def _meta(pasta: Path) -> dict:
    try:
        dados = yaml.safe_load((pasta / "meta.yaml").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"{pasta.name}: meta.yaml não encontrado") from None
    except yaml.YAMLError as e:
        raise ValueError(f"{pasta.name}: meta.yaml inválido ({e})") from None
    if not isinstance(dados, dict):
        raise ValueError(f"{pasta.name}: meta.yaml inválido")
    for campo in ("titulo", "autor_ou_fonte"):
        if not str(dados.get(campo) or "").strip():
            raise ValueError(f"{pasta.name}: campo obrigatório vazio no meta.yaml: {campo}")
    id_ = dados.get("id")
    if not isinstance(id_, int) or id_ < ID_CONTRIBUICAO_MIN or str(id_) != pasta.name:
        raise ValueError(f"{pasta.name}: id do meta.yaml inválido ou diferente do nome da pasta")
    return dados


def arquivo_de_conteudo(pasta: Path) -> Path:
    candidatos = [p for p in pasta.iterdir() if p.stem == "conteudo" and p.suffix.lower() in EXTENSOES]
    if len(candidatos) != 1:
        raise ValueError(f"{pasta.name}: precisa de exatamente um arquivo de conteúdo (conteudo.pdf, .txt ou .md)")
    return candidatos[0]


def hash_contribuicao(pasta: Path) -> str:
    """Muda quando o meta.yaml ou o conteúdo mudam (ex.: o dono editou o PR antes do merge)."""
    h = hashlib.sha256()
    for p in (pasta / "meta.yaml", arquivo_de_conteudo(pasta)):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _linhas(conteudo: Path) -> list[Line]:
    if conteudo.suffix.lower() == ".pdf":
        try:
            paginas = [clean_page(t) for t in extract_pages(conteudo)]
        except Exception as e:  # PDF hostil pode quebrar o pypdf de muitos jeitos; não pode derrubar a ingestão
            raise ValueError(f"{conteudo.parent.name}: PDF ilegível ({type(e).__name__})") from None
        if sum(len(t) for t in paginas) < MIN_CARACTERES_PDF:
            raise ValueError(f"{conteudo.parent.name}: o PDF não tem texto extraível (escaneado?)")
        return [Line(n, linha) for n, texto in enumerate(paginas, start=1) for linha in texto.splitlines() if linha]
    texto = conteudo.read_text(encoding="utf-8", errors="replace")
    linhas = [Line(0, l.strip()) for l in texto.splitlines() if l.strip()]
    if not linhas:
        raise ValueError(f"{conteudo.parent.name}: o conteúdo está vazio")
    return linhas


def ler_contribuicao(pasta: Path) -> tuple[DocMeta, list[Section]]:
    """Levanta `ValueError` com mensagem clara se o `meta.yaml` ou o conteúdo forem inválidos."""
    pasta = Path(pasta)
    dados = _meta(pasta)
    titulo, autor = str(dados["titulo"]).strip(), str(dados["autor_ou_fonte"]).strip()
    meta = DocMeta(doc_id=dados["id"], tema=f"Contribuição: {titulo}", prioridade="M",
                   questoes_levantamento=None, arquivo=f"contribuicoes/{dados['id']}")
    return meta, [Section(1, f"{titulo} ({autor})", _linhas(arquivo_de_conteudo(pasta)))]
