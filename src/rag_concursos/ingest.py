"""Pipeline de ingestão incremental: só reprocessa PDFs novos, alterados ou removidos."""

import re
from dataclasses import dataclass, field
from pathlib import Path

from pypdf.errors import PyPdfError

from rag_concursos.contribuicoes.leitor import hash_contribuicao, ler_contribuicao
from rag_concursos.index.embedder import Embedder
from rag_concursos.material.chunker import chunk_document
from rag_concursos.material.parser import parse_document
from rag_concursos.material.questions import parse_material_questions
from rag_concursos.pdf_text import file_hash
from rag_concursos.storage import db
from rag_concursos.storage.db import Conexao

_DOC_NO_NOME = re.compile(r"^DOC (\d{2})\b")


@dataclass
class IngestReport:
    processados: list[int] = field(default_factory=list)
    ignorados: list[int] = field(default_factory=list)
    removidos: list[int] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)


def _fontes(docs_dir: Path, contribuicoes_dir: Path | None):
    """(nome para o relatório, id conhecido pelo nome ou None, função que devolve (hash, meta, seções))."""
    for pdf in sorted(Path(docs_dir).glob("DOC *.pdf")):
        m = _DOC_NO_NOME.match(pdf.name)
        yield pdf.name, int(m.group(1)) if m else None, lambda pdf=pdf: (file_hash(pdf), *parse_document(pdf))
    if contribuicoes_dir is None or not Path(contribuicoes_dir).is_dir():
        return
    for pasta in sorted(p for p in Path(contribuicoes_dir).iterdir() if p.is_dir() and p.name.isdigit()):
        yield (f"contribuição {pasta.name}", int(pasta.name),
               lambda pasta=pasta: (hash_contribuicao(pasta), *ler_contribuicao(pasta)))


def ingest_documents(docs_dir: Path, conn: Conexao, embedder: Embedder,
                     contribuicoes_dir: Path | None = None) -> IngestReport:
    """DOCs do material e contribuições aprovadas, na mesma passagem (o que não aparecer é removido).

    Cada documento é gravado numa transação, com os embeddings dos trechos: uma queda no meio deixa o banco
    consistente. Se o modelo de embeddings mudou, todos os documentos são reprocessados.
    """
    report = IngestReport()
    mesmo_modelo = db.modelo_do_indice(conn) in (None, embedder.nome)
    known = db.get_doc_hashes(conn) if mesmo_modelo else {}
    if not mesmo_modelo:  # vetores de modelos diferentes não se comparam (nem têm a mesma dimensão)
        conn.execute("UPDATE trechos SET embedding = NULL")

    vistos: set[int] = set()
    for nome, id_pelo_nome, ler in _fontes(docs_dir, contribuicoes_dir):
        if id_pelo_nome is not None:  # mesmo com erro de leitura, não é tratado como removido
            vistos.add(id_pelo_nome)
        try:
            h, meta, sections = ler()
        except (ValueError, PyPdfError, OSError) as e:
            report.erros.append(f"{nome}: {e}")
            continue
        vistos.add(meta.doc_id)
        if known.get(meta.doc_id) == h:
            report.ignorados.append(meta.doc_id)
            continue
        chunks = chunk_document(meta, sections)
        questoes = [q for s in sections if s.nome == "Questões inéditas" for q in parse_material_questions(meta, s)]
        novos = embedder.embed_passages([c.texto for c in chunks]) if chunks else None
        db.replace_document(conn, meta, h, chunks, questoes, novos)
        report.processados.append(meta.doc_id)

    for doc_id in sorted(set(db.get_doc_hashes(conn)) - vistos):
        db.delete_document(conn, doc_id)
        report.removidos.append(doc_id)

    if not report.erros or mesmo_modelo:  # com erro, um DOC pode ter ficado com vetores do modelo antigo
        db.definir_modelo_do_indice(conn, embedder.nome)
    if report.processados or report.removidos:
        db.cache_clear(conn)  # respostas antigas podem citar páginas que mudaram
    return report
