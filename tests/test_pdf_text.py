from rag_concursos.pdf_text import clean_page, extract_pages, file_hash

PAGINA = """DOC 01. SQL e SGBDs
Material de estudo. Confira leis, versões e normas na fonte oficial. Página 16
5. Questões inéditas
pcimarkpci MjgwNDowN2YwOjY0ODA6NGFhYjo=:V2VkLCAwOSBEZWM=
Questão 1 (estilo FGV)"""


def test_remove_cabecalho_rodape_e_marca():
    out = clean_page(PAGINA, doc_title="DOC 01. SQL e SGBDs")
    assert out == "5. Questões inéditas\nQuestão 1 (estilo FGV)"


def test_remove_linha_concursos_de_ti():
    txt = "Concursos de TI: Desenvolvimento de Sistemas   |   Prioridade: A | Questões no levantamento: 21\nTexto"
    assert clean_page(txt) == "Texto"


def test_extrai_doc01_real(docs_dir):
    pages = extract_pages(docs_dir / "DOC 01 - SQL e SGBDs.pdf")
    assert len(pages) == 23
    assert pages[0].startswith("DOC 01. SQL e SGBDs")


def test_file_hash_estavel(tmp_path):
    f = tmp_path / "a.bin"
    f.write_bytes(b"abc")
    assert file_hash(f) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
