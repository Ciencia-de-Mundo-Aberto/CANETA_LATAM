"""A Word file converted from a PDF, and what the opening of a Word file says about who signs."""

import re

from caneta import authors, export, from_pdf, manuscript_import, overview, prepare
from caneta import project as store

LINE = "Um parágrafo de verdade, com texto bastante para ocupar mais de uma linha da página e passar do limite usado aqui"
WORDS = "água barco casa doce erva folha gato hora".split()


def test_headers_of_the_pages_and_cut_paragraphs():
    md = "\n\n".join(["**1**", "**INTRODUÇÃO**", f"{LINE}, que continua"] + [x for n in range(6) for x in ("**Minha Revista**", f"{n + 1}", f"{WORDS[n]} e termina na página seguinte.", f"{LINE} e")]
                     + ["segue até o fim."])
    text, was = from_pdf.tidy(md)
    assert was and "Minha Revista" not in text
    assert text.startswith("**1** **INTRODUÇÃO**\n\nUm parágrafo") and text.endswith("limite usado aqui e segue até o fim.")


def test_margins_read_as_quotations():
    md = "\n>\n".join(f"> {LINE}, número {n}." for n in range(12)) + "\n>\n> • um item da lista;"
    text, was = from_pdf.tidy(md)
    assert was and ">" not in text and "- um item da lista;" in text


def test_an_ordinary_text_is_not_touched():
    md = f"# Introdução\n\n{LINE}.\n\n> Uma citação longa.\n\nTexto que termina sem ponto\n\nOutro parágrafo.\n"
    assert from_pdf.tidy(md) == (md, False)


def test_what_an_ordinary_text_repeats_stays():
    table = "Tabela {n}: um título\n\nFonte: elaboração própria (2024)\n\nConcordo totalmente\n\n" + LINE + " em https://exemplo.br/{n}"
    md = "\n\n".join(table.format(n=n) for n in range(8))
    assert from_pdf.tidy(md) == (md, False)
    cut = "\n\n".join(f"{LINE} e\n\nMinha Revista\n\n{WORDS[n]} segue.\n\nFonte: elaboração própria (2024)" for n in range(8))
    text, was = from_pdf.tidy(cut)
    assert was and text.count("Fonte: elaboração própria") == 8 and "Minha Revista" not in text


def test_who_signs():
    people, rest = authors.from_opening("Fulana de Tal ([fulana@exemplo.br](mailto:fulana@exemplo.br)), ORCID: <https://orcid.org/0000-0002-1825-0097>\n\n"
                                        "Universidade Inventada (UI)")
    assert people == [{"name": "Fulana de Tal", "email": "fulana@exemplo.br", "orcid": "0000-0002-1825-0097",
                       "affiliation": "Universidade Inventada (UI)"}] and not rest
    text = "Fulana de Tal\n\nUniversidade Inventada"
    assert authors.from_opening(text) == ([], text)  # without an iD, a name is not told from any other line


def article(tmp_path, opening: str, extra: str = "") -> store.Project:
    f = tmp_path / "a.md"
    body = "Este estudo mostra que a escola e a família são importantes para o hábito de comer frutas, como já se via nos outros."
    f.write_text(f"{opening}\n\n{body}\n\nPalavras-chave: escola; fruta; hábito.\n\n# Introdução\n\n{body}\n{extra}", encoding="utf-8")
    return manuscript_import.import_article(f, lang="pt_BR")


def test_the_opening_is_not_the_abstract(tmp_path):
    proj = article(tmp_path, "Fulana de Tal, ORCID: 0000-0002-1825-0097\n\nUniversidade Inventada\n\nResumo\n\nAbstract")
    assert [(s.title, s.kind) for s in proj.sections] == [("Resumo", "abstract"), ("Introdução", "intro")]
    assert authors.get(proj)[0]["orcid"] == "0000-0002-1825-0097"
    items = {i["id"]: i for i in prepare.checklist(proj)}
    assert "“Abstract”, o texto está em português" in items["abstract_lang"]["detail"]
    assert items["keywords"]["state"] != "todo"


def test_the_same_problem_is_one_point_with_its_places(tmp_path):
    cite = "Outros autores já mediram isso no passado (Tavares, 2012)."
    proj = article(tmp_path, "# Resumo", f"\n{cite}\n\n# Resultados\n\n{cite}\n\n# Referências\n\n"
                   "Tavares, B. (2022). Um estudo inventado sobre rios. Revista Inventada, 3(2), 1-9.\n")
    mine = [p for p in overview.points(proj)[0] if "Tavares" in p["descricao"]]
    assert len(mine) == 1 and [a["section_title"] for a in mine[0]["also"]] == ["Resultados"]
    overview.set_aside(proj, mine[0]["mark"])
    found, aside = overview.points(proj)
    assert not [p for p in found if "Tavares" in p["descricao"]] and len(aside) == 1


def test_no_column_is_narrower_than_its_longest_word(tmp_path):
    import pypandoc

    rows = "\n".join(f"| {a} | {'texto comprido da coluna ' * 6} | {'outro texto comprido ' * 6} |" for a in ("Transparência", "Custo"))
    f = tmp_path / "t.md"
    f.write_text(f"| | A | B |\n|---|---|---|\n{rows}\n", encoding="utf-8")
    out = pypandoc.convert_file(str(f), "native", format="markdown", extra_args=[f"--lua-filter={export.TABLE_FILTER}"])
    widths = [float(w) for w in re.findall(r"ColWidth ([\d.]+)", out)]
    assert len(widths) == 3 and widths[0] > 0.19 and sum(widths) <= 1


def test_widths_that_came_with_the_table_change_only_where_a_word_would_be_cut(tmp_path):
    import pypandoc

    def widths(first: str, cols: tuple[int, int]) -> list[float]:
        a, b = cols
        f = tmp_path / "t.md"
        f.write_text(f"{'-' * (a + b + 1)}\n{'A':<{a}} {'B':<{b}}\n{'-' * a} {'-' * b}\n{first:<{a}} {'texto ' * 8}\n\n{'x':<{a}} outro\n{'-' * (a + b + 1)}\n", encoding="utf-8")
        out = pypandoc.convert_file(str(f), "native", format="markdown", extra_args=[f"--lua-filter={export.TABLE_FILTER}"])
        return [float(w) for w in re.findall(r"ColWidth ([\d.]+)", out)]

    kept, changed = widths("Custo", (20, 50)), widths("Transparência", (13, 200))
    assert kept[0] < 0.31 and kept[1] < 0.75
    assert 0.2 < changed[0] < 0.23 and sum(changed) <= 1


def test_pages_say_when_the_reference_list_is_typed(tmp_path):
    from fastapi.testclient import TestClient

    from caneta.app import create_app

    works = "\n\n".join(f"{n}, B. (20{i + 10}). Um estudo inventado sobre rios. Revista Inventada, 3(2), 1-9."
                        for i, n in enumerate(("Tavares", "Moreira", "Pinto")))
    proj = article(tmp_path, "# Resumo", f"\n# Referências\n\n{works}\n")
    c = TestClient(create_app(token="t", ), base_url="http://127.0.0.1")
    c.get("/auth", params={"t": "t"})
    for page in ("references", "export"):
        html = c.get(f"/p/{proj.slug}/{page}").text
        assert "em “Referências”: 3." in html and "Ainda não há referências" not in html
