"""Exported documents carry only the project's own images."""

import os
import re
import struct
import zipfile
import zlib

import pypandoc
import pytest

from caneta import export, images, prepare
from caneta import project as store


def png(path, rgb=b"\xff\0\0"):
    raw = b"".join(b"\0" + rgb * 8 for _ in range(8))
    chunks = [(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)), (b"IDAT", zlib.compress(raw)), (b"IEND", b"")]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"".join(
        struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d)) for t, d in chunks))
    return path


@pytest.fixture
def project():
    return store.create("Mapa da área")


def word(project, text):
    """(number of images, text) of the Word file."""
    project.write_section(project.sections[1].id, text, "test")
    path = export.export(project, "docx")
    with zipfile.ZipFile(path) as z:
        n = sum(x.startswith("word/media/") for x in z.namelist())
    return n, " ".join(pypandoc.convert_file(str(path), "plain", format="docx", extra_args=["--wrap=none"]).split())


@pytest.mark.parametrize("name", ["mapa.png", "mapa da área.png", "50% umidade.png"])
def test_images_of_the_project_stay(project, name):
    png(project.path / "figures" / name)
    png(project.path / "material/latex-source/antiga.png", b"\0\0\xff")
    link = name.replace("%", "%25").replace(" ", "%20")
    n, text = word(project, f"![Mapa](figures/{link}){{#fig:m width=50%}}\n\nTexto e ![](antiga.png) no meio.")
    assert n == 2 and "NÃO INCLUÍDA" not in text and "Mapa" in text


def test_image_from_another_folder_is_named_and_left_out(project, tmp_path):
    outside = png(tmp_path / "outra pasta" / "foto.png")
    climb = os.path.relpath(outside, project.path).replace(os.sep, "/")
    for link in (outside.as_posix(), climb, outside.as_uri(), "nada.png"):
        n, text = word(project, f"Antes. ![Uma *foto*]({link.replace(' ', '%20')}) Depois.")
        assert n == 0, link
        assert "[FIGURA NÃO INCLUÍDA: Uma foto." in text and "Antes." in text and "Depois." in text, text
        assert images.find(project, link) is None
    assert "foto.png" in word(project, f"![]({climb.replace(' ', '%20')})")[1]  # no caption: the file's name


@pytest.mark.skipif(os.name == "nt", reason="links need a permission on Windows")
def test_link_inside_the_project_to_a_file_outside(project, tmp_path):
    outside = png(tmp_path / "foto.png")
    (project.path / "figures").mkdir(exist_ok=True)
    (project.path / "figures" / "foto.png").symlink_to(outside)
    assert word(project, "![Foto](figures/foto.png)")[0] == 0


def test_the_rest_of_the_document_does_not_change(project):
    """Going through images.own_only gives the same document pandoc gave directly."""
    png(project.path / "figures" / "mapa.png")
    md = ("---\ntitle: Mapa\nlang: pt-BR\n---\n\n# Introdução {#sec:a}\n\nTexto[^1] com $x^2$ e *ênfase* [@a, p. 3].\n\n"
          "| a | b |\n|---|--:|\n| 1 | 2 |\n\n: Tabela {#tbl:a}\n\n![Mapa](figures/mapa.png){#fig:m}\n\n[^1]: Nota.\n")
    for to in ("latex", "plain", "html"):
        assert (pypandoc.convert_text(images.own_only(project, md), to, format="json", extra_args=["--standalone"])
                == pypandoc.convert_text(md, to, format="markdown", extra_args=["--standalone"]))


def test_latex_of_the_pdf_points_to_project_files_only(project, tmp_path):
    png(project.path / "figures" / "mapa.png")
    outside = png(tmp_path / "foto.png").as_posix()
    md = (f"![A]({outside})\n\n![B](figures/mapa.png)\n\n\\includegraphics[width=2cm]{{{outside}}}\n\n"
          "\\begin{figure}\n\\includegraphics{figures/mapa}\n\\end{figure}\n")
    tex = pypandoc.convert_text(images.own_only(project, md), "latex", format="json")
    assert str(tmp_path) not in tex.replace(str(project.path), "")
    assert tex.count("NÃO INCLUÍDA") == 2 and "figures/mapa.png" in tex and "{figures/mapa}" in tex


def test_checklist_names_images_that_are_not_in_the_project(project, tmp_path):
    outside = png(tmp_path / "foto.png").as_posix()
    png(project.path / "figures" / "mapa.png")
    project.write_section(project.sections[1].id, f"![A]({outside}) ![B](figures/mapa.png) ![C](https://x.br/y.png)", "t")
    item = next(i for i in prepare.checklist(project) if i["id"] == "figures")
    assert re.findall(r"\w+\.png", item["detail"]) == ["foto.png"]
