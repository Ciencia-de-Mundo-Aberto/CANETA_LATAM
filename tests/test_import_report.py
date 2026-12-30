"""The import says what it could not bring: comments, tracked changes, reference-manager citations, charts."""

import zipfile

import pytest
from fastapi.testclient import TestClient

from caneta import import_report, manuscript_import
from caneta import project as store
from caneta.app import create_app

FIELD = ('<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> ADDIN ZOTERO</w:instrText></w:r>'
         '<w:r><w:instrText>_ITEM CSL_CITATION {{"id": "ADDIN"}}</w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>'
         '<w:r><w:t>(Souza, 2021)</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>').replace("{{", "{").replace("}}", "}")
CHANGES = ('<w:ins w:id="1" w:author="x"><w:r><w:t> entrou</w:t></w:r></w:ins>'
           '<w:del w:id="2" w:author="x"><w:r><w:delText> saiu</w:delText></w:r></w:del>')
COMMENTS = ('<?xml version="1.0"?><w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:comment w:id="0"><w:p/></w:comment><w:comment w:id="1"><w:p/></w:comment></w:comments>')


@pytest.fixture
def docx(tmp_path):
    """A Word file made by pandoc, with a Zotero citation, tracked changes and comments put in by hand."""
    import pypandoc

    plain, path = tmp_path / "plain.docx", tmp_path / "artigo.docx"
    pypandoc.convert_text("# Introdução\n\nTexto do autor MARCA.\n", "docx", format="markdown", outputfile=str(plain))
    with zipfile.ZipFile(plain) as src, zipfile.ZipFile(path, "w") as out:
        for item in src.infolist():
            data = src.read(item).decode("utf-8") if item.filename.endswith(".xml") else src.read(item)
            if item.filename == "word/document.xml":
                at = data.index("</w:r>", data.index("MARCA")) + len("</w:r>")
                data = data[:at] + FIELD + CHANGES + data[at:]
            if item.filename != "word/comments.xml":
                out.writestr(item, data)
        out.writestr("word/comments.xml", COMMENTS)
    return path


def test_word_file_is_counted(docx, tmp_path):
    assert import_report.lost(docx) == {"citations": 1, "comments": 2, "changes": 2}
    assert import_report.lost(tmp_path / "plain.docx") == {}


def test_author_is_told_until_dismissing(docx):
    proj = manuscript_import.import_article(docx)
    text = "".join(proj.read_section(s.id) for s in proj.sections)
    assert "(Souza, 2021)" in text and "entrou" in text and "saiu" not in text  # as the notice says
    client = TestClient(create_app())
    url = f"/p/{proj.slug}/s/{proj.sections[0].id}"
    page = client.get(url).text
    assert "1 citação(ões) do Zotero" in page and "2 comentário(s)" in page and "2 alteração(ões)" in page
    client.post(f"/p/{proj.slug}/import-report/dismiss")
    assert "O que não veio" not in client.get(url).text and store.load(proj.slug).sections


def test_broken_bib_of_a_latex_project_is_told(tmp_path, monkeypatch):
    path = tmp_path / "p.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("main.tex", "\\documentclass{article}\\begin{document}\\section{Introdução}Texto.\\end{document}")
        z.writestr("refs.bib", "@article{a, title = {sem fim")
    proj = manuscript_import.import_article(path)
    assert proj.data["import_report"] == {"bibs": 1} and not proj.references()


def test_odt_is_counted(tmp_path):
    path = tmp_path / "a.odt"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("content.xml", '<text:reference-mark-start text:name="ZOTERO_ITEM CSL_CITATION {}"/>'
                   '<office:annotation office:name="1"/><office:annotation-end office:name="1"/><text:changed-region/>')
    assert import_report.lost(path) == {"citations": 1, "comments": 1, "changes": 1}


def test_other_formats_have_nothing_to_tell(tmp_path):
    (tmp_path / "a.md").write_text("x", encoding="utf-8")
    (tmp_path / "a.docx").write_bytes(b"nada")
    assert import_report.lost(tmp_path / "a.md") == import_report.lost(tmp_path / "a.docx") == {}
