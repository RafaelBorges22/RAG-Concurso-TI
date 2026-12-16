"""Extração de texto dos PDFs e remoção de cabeçalhos, rodapés e marcas d'água."""

import hashlib
import re
from pathlib import Path

from pypdf import PdfReader

_RODAPE = re.compile(r"^Material de estudo\. Confira leis, versões e normas na fonte oficial\. Página \d+$")
_CONCURSOS = re.compile(r"^Concursos de TI:")
_MARCA = re.compile(r"^pcimarkpci")


def extract_pages(path: Path) -> list[str]:
    """Texto cru de cada página ("" quando a página não tem texto)."""
    return [page.extract_text() or "" for page in PdfReader(path).pages]


def clean_page(text: str, doc_title: str | None = None) -> str:
    """Remove rodapé, linha 'Concursos de TI', título repetido e marca d'água pcimarkpci."""
    out: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if _RODAPE.match(line) or _CONCURSOS.match(line) or _MARCA.match(line):
            continue
        if doc_title is not None and line == doc_title:
            continue
        if not line and (not out or not out[-1]):
            continue
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return "\n".join(out)


def file_hash(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
