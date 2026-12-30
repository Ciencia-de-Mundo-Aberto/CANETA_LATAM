"""Reference data kept as it is: titles, every author, volume and pages."""

from caneta import references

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
