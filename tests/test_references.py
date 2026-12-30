"""Reference data kept as it is: titles, every author, volume and pages."""

from caneta import export, references
from caneta import project as store

BIB = """@string{paz = "Papéis Avulsos de Zoologia"}
@article{a, author={Silva, Ana and Souza, João}, title={Hidroides da Bacia de Sergipe-Alagoas no Brasil}, journal=paz,
  year={2020}, volume={3}, pages={1--9}}
@article{b, author={Silva, Ana}, title={Deep Learning for {ECG} Signals in Alagoas}, journaltitle={Nature},
  date={2021}, langid={english}}
@inproceedings{c, author={Silva, Ana}, title={O uso do MapBiomas}, booktitle={Anais do Simpósio de Informática},
  year={2021}, hyphenation = "english"}
"""


def test_bib_titles_keep_their_capitals(tmp_path):
    path = tmp_path / "a.bib"
    path.write_text(BIB, encoding="utf-8")
    a, b, c = references.import_bibtex(path)
    assert a["title"] == "Hidroides da Bacia de Sergipe-Alagoas no Brasil"
    assert a["container-title"] == "Papéis Avulsos de Zoologia" and a["volume"] == "3" and a["page"] == "1-9"
    assert b["title"] == "Deep Learning for ECG Signals in Alagoas"
    assert b["language"] == "en-US" and "language" not in a  # the language is the file's, not the trick's
    assert c["title"] == "O uso do MapBiomas" and c["container-title"] == "Anais do Simpósio de Informática"


def _doaj(**bib):
    return {"id": "x", "bibjson": {"title": "Hidroides de Sergipe", "year": "2020", "start_page": "12", "end_page": "30",
            "author": [{"name": f"Autor {n}"} for n in "ABCDEFGH"],
            "journal": {"title": "Papéis Avulsos", "volume": "60", "number": "2", "issns": ["0031-1049"]}, **bib}}


def test_search_brings_every_author_volume_issue_and_pages():
    from latam_oa_mcp import server

    doaj = server._doaj_article(_doaj())
    assert (doaj["volume"], doaj["issue"], doaj["pages"]) == ("60", "2", "12-30") and len(doaj["authors"]) == 8
    assert server._doaj_article(_doaj(start_page="7", end_page="7"))["pages"] == "7"
    assert server._doaj_article(_doaj(start_page=None, end_page=None))["pages"] is None
    crossref = server._crossref_item({"title": ["Hidroides de Sergipe"], "volume": "60", "article-number": "e2020",
                                      "issued": {"date-parts": [[2020]]}, "author": [{"family": "A", "given": "B"}]})
    assert crossref["pages"] == "e2020" and crossref["volume"] == "60"
    merged = server._merge_results([("doaj", [{**doaj, "pages": None}]), ("crossref", [{**crossref, "issue": "9"}])])
    assert len(merged) == 1 and merged[0]["pages"] == "e2020" and merged[0]["issue"] == "2"


def test_search_result_keeps_the_place_of_the_article(monkeypatch):
    import asyncio

    from latam_oa_mcp import server

    found = {**server._doaj_article(_doaj()), "diamond": True, "links": ["https://exemplo.br/1"]}

    async def ranked(*a, **k):
        return {"articles": [found], "errors": [], "excluded": {}}

    async def nothing(*a, **k):
        return None

    monkeypatch.setattr(server, "_scielo_ranked", ranked)
    monkeypatch.setattr(server, "_enrich_from_landing", nothing)
    out = asyncio.run(server.search_papers("hidroides Sergipe", sources=["scielo"], save_okf=False))
    paper = out["papers"][0]
    assert len(paper["authors"]) == 8 and (paper["volume"], paper["issue"], paper["pages"]) == ("60", "2", "12-30")
    item = references.csl_from_paper(paper, set())
    assert len(item["author"]) == 8 and (item["volume"], item["issue"], item["page"]) == ("60", "2", "12-30")


def test_abnt_list_shows_volume_issue_and_pages(tmp_path):
    import pypandoc
    from latam_oa_mcp import server

    proj = store.create("Hidroides", root=tmp_path)
    ref = references.csl_from_paper(server._doaj_article(_doaj()), set())
    proj.save_references([ref])
    proj.data["csl"] = "abnt"
    proj.save()
    proj.write_section(proj.sections[0].id, f"Texto [@{ref['id']}].", "test")
    path = export.export(proj, "docx")
    plain = " ".join(pypandoc.convert_file(str(path), "plain", format="docx").split())
    assert "v. 60" in plain and "n. 2" in plain and "p. 12–30" in plain, plain
