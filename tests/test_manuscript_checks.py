"""The checks that compare a section with the rest of the manuscript: what each one must find, and what it must not."""

import pytest

from caneta import export, manuscript_checks, prepare
from caneta import project as store
from caneta.llm.base import NullProvider
from caneta.manuscript_checks import Manuscript, Part
from caneta.review import rounds

LIST = """SOUZA, Ana; LIMA, Rui. Solos do semiárido. Revista de Solos, 2021.

KHOO, Shaun. Article charges. Liber Quarterly, 2019.

DE FILIPPO, Daniela. Ciencia abierta. Arbor, 2022.

Springer Nature. (2025). Acordo com a CAPES. Comunicado de imprensa.

CANETA contributors. (2026). CANETA (Versão 0.1.8). Programa de computador."""
CITED = ("Isso é conhecido (Souza; Lima, 2021; Springer Nature, 2025; CANETA contributors, 2026). "
         "A pesquisa de Khoo (2019) e a de De Filippo (2022) concordam.")
FILL = "O solo da região guarda pouca água durante o verão, e a planta responde com raízes fundas. " * 25


def found(*texts, at=0, refs=None):
    """The findings of one of the sections given as (title, kind, text) or only text."""
    parts = [Part(str(i), *(t if isinstance(t, tuple) else (f"Parte {i}", "custom", t))) for i, t in enumerate(texts)]
    return manuscript_checks.check(Manuscript(parts, refs), str(at))


def said(*texts, **kw):
    return " | ".join(f["descricao"] for f in found(*texts, **kw))


def rules(*texts, **kw):
    return [f["rule"] for f in found(*texts, **kw)]


REFERENCES = ("Referências", "custom", LIST)


# ------------------------------------------------------------------ typed citations and the typed list
def test_citations_in_the_list_make_one_low_notice():
    out = found(CITED, REFERENCES)
    assert [(f["rule"], f["prioridade"]) for f in out] == [("11", "baixa")] and "5" in out[0]["descricao"]
    assert found(CITED, REFERENCES, at=1) == []


@pytest.mark.parametrize("cite, words", [
    ("(Prado, 2020)", "não na lista"), ("Conforme Prado (2020), sim.", "Prado (2020)"),
    ("(Souza; Lima, 2012)", "outro ano (2021)"), ("(Kho, 2019)", "nome parecido: KHOO"),
    ("(Souza; Lima, 2021; Prado, 2020)", "Prado, 2020 está no texto")])
def test_citations_that_do_not_match_the_list(cite, words):
    assert words in said(CITED + " " + cite, REFERENCES)


@pytest.mark.parametrize("text", ["França (2018). O consórcio saiu.", "O evento (Porto Alegre, 2020) reuniu muitos.",
                                  "Os dados de WoS, Khoo (2019) usou."])
def test_places_and_loose_words_are_not_missing_citations(text):
    assert rules(CITED + "\n\n" + text, REFERENCES) == ["11"]


def entries(n, **kw):
    names = "Abreu Bastos Castro Dias Esteves Farias Gomes Horta Ibarra Junqueira Klein Lobo Matos Nunes Osorio Paiva Quintela Rocha".split()
    return [f"{names[i]}, A., & Prado, B. ({2001 + i}). Um título. *Revista*, 3({i}), 1–9." for i in range(n)], \
        [f"Isso já foi visto ({names[i]} & Prado, {2001 + i})." for i in range(n)]


def test_a_list_with_no_heading_is_found_at_the_end_of_the_last_section():
    items, cites = entries(9)
    text = " ".join(cites[:-1]) + "\n\n" + "\n\n".join(items)
    out = found("Outra parte.", ("Conclusão", "conclusion", text), at=1)
    assert [f["rule"] for f in out] == ["11", "13"] and out[1]["excerpt"].startswith("Ibarra")


def test_a_list_that_was_not_understood_reports_nothing():
    _, cites = entries(18)
    strange = "\n\n".join(f"Obra número {i}, sem o nome de quem escreveu, saiu em {1950 + i}." for i in range(9))
    ms = Manuscript([Part("0", "Texto", "custom", " ".join(cites)), Part("1", "Referências", "custom", strange)])
    assert ms.entries == [] and manuscript_checks.check(ms, "0") == []


def test_the_list_itself():
    extra = LIST + "\n\nPRADO, Rui. Um livro que o texto não cita. Editora, 2015.\n\nNUNES, Eva. Um texto que ficou sem data. Editora."
    out = [f["descricao"] for f in found(CITED + " (Nunes, s.d.)", ("7 REFERÊNCIAS", "custom", extra), at=1)]
    assert len(out) == 2 and "sem ano" in " ".join(out) and "não achei citação" in " ".join(out)
    twice = LIST + "\n\nKHOO, Shaun. Article charges. LIBER Quarterly, 2019."
    assert "duas vezes" in said(CITED, ("Referências", "custom", twice), at=1)


def test_a_list_cited_by_number_is_not_called_uncited():
    assert found("Isso é conhecido [1, 2] e discutido [3-5].", REFERENCES, at=1) == []


# ------------------------------------------------------------------ numbers
def abstract(text, body):
    return said(("Resumo", "abstract", text), ("Resultados", "results", FILL + body))


def test_numbers_of_the_abstract_must_be_in_the_body():
    body = "Foram 858 plantas; 39,86% floriram, de um total de 1.230.500 sementes."
    assert "885" in abstract("Vimos 885 plantas.", body)
    assert abstract("Vimos 858 plantas, 40% floriram, e 1,2 milhão de sementes. A versão 0.1.8 ajudou.", body) == ""
    assert said(("Resumo", "abstract", "Vimos 885 plantas."), "Texto curto.") == ""  # the body is still being written


def test_digits_that_changed_places():
    body = "Os 1.687 artigos foram lidos. Dos 1.687, vários são de 2012 e outros de 2021."
    assert "1.687 aparece 2 vez" in said("Lemos os 1.678 artigos em 2021.", body)
    assert said(body, "Lemos os 1.678 artigos.") == ""  # the rarer one is the suspect
    assert said("Foram 57,85% dos artigos.", "Foram 57,58% dos periódicos, isto é, 57,58%.") == ""


def test_counts_that_do_not_fit_their_shares_and_sums():
    ok = "Foram 62,7% (538) abertas, 39,86% (342) diamante e 22,84% (196) ouro."
    assert said(ok) == "" and "62,7% (583)" in said(ok.replace("538", "583"))
    assert "daria 33" in said("A soma (14 + 8 + 11 = 35) confere.") and said("A soma (14 + 8 + 11 = 33) confere.") == ""
    assert said("A soma 1.402 + 428 − 143 = 1.687 confere, e a reação 2 + x = 5 também.") == ""


TABLE = "| Item | Quantos |\n|:--|--:|\n| Um tipo | 67 |\n| Outro tipo | 12 |\n| Mais um | {n} |\n{total}"


def test_tables_that_do_not_add_up():
    assert "somam 94" in said(TABLE.format(n=15, total="| Total | 93 |\n"))
    assert said(TABLE.format(n=15, total="| Total | 94 |\n")) == ""
    assert "fala em 93" in said("Os 93 avisos foram lidos.\n\n" + TABLE.format(n=15, total=""))
    assert said("Os 94 avisos foram lidos, de 93 pessoas.\n\n" + TABLE.format(n=15, total="")) == ""
    shares = "| Item | % |\n|:--|--:|\n| Um | 33,3 |\n| Dois | 33,3 |\n| Três | 33,3 |\n| Total | 100,0 |\n"
    assert said(shares) == ""  # rounding


def test_tables_and_figures_that_are_not_there():
    assert "Tabela 7" in said("Veja a Tabela 7 e a Tabela 1.\n\nTabela 1 – Os dados.")
    assert "Tabela 1" not in said("Veja a Tabela 7 e a Tabela 1.\n\nTabela 1 – Os dados.").replace("Tabela 7", "")
    assert said("Veja a Figura 1.", "![Mapa](figures/m.png)") == ""
    assert said("Veja a Tabela 1.", TABLE.format(n=1, total="")) == ""
    assert said("Veja a Figura 2.\n\n**Figura 2.** O mapa.") == ""


# ------------------------------------------------------------------ words, paragraphs, acronyms, versions
def test_repeated_words_and_paragraphs():
    assert "que que" in said("O grupo que que detém o mercado.")
    assert said("Ele disse que nós nos vemos. O grupo Duran Duran tocou. Muito muito bom.") == ""
    long = "Por fim, os artigos foram recuperados nas duas bases, e os totais somam mais do que o corpus da pesquisa inteira."
    assert "repete outro, da seção “Parte 0”" in said(long, "Outra coisa aqui.\n\n" + long, at=1)
    assert said(long, "Outra coisa aqui.\n\n" + long, at=0) == ""  # said once, where it comes back
    assert said(("Resumo", "abstract", long), long, at=1) == ""


def test_sentences_cut_in_the_middle():
    assert "terminar no meio" in said("Isso depende da revista, do autor e da\n\nOutro parágrafo inteiro.")
    assert "faltar um pedaço" in said("Isso se deve à base, e não apenas da O contraste entre os tipos é claro.")
    assert said("Ele leu no O Globo e no Estadão. O item é o seguinte:\n\n- um\n\nFim.") == ""


def test_very_long_sentences():
    words = "uma planta cresce devagar perto daquele rio enquanto chove".split()
    assert "81 palavras" in said(" ".join(words * 9) + ".") and said(" ".join(words * 7) + ".") == ""


def test_sentences_end_before_a_citation_in_the_text_and_at_each_item():
    words = " ".join("uma planta cresce devagar perto daquele rio enquanto chove".split() * 4)
    assert said(f"{words}. @souza2021 viu que {words}.") == "" and said(f"- {words}\n- {words}\n- fim.") == ""


def test_acronyms_are_explained_once_in_the_manuscript():
    assert "PNCE" in said("Seguimos o PNCE nesta etapa.") and "XXX" not in said("Conferir XXX depois.")
    assert said("Seguimos o PNCE nesta etapa.", "O Plano Nacional de Ciência (PNCE) existe.") == ""
    assert said("Use a CANETA (Central de Assistência e Navegação) no texto.") == ""
    assert said("No século XXI, a IA, o DOI e o PDF são comuns (BRASIL, 1988).") == ""
    assert said("Seguimos o PNCE.", "O PNCE de novo.", at=1) == ""


def test_versions_that_change_along_the_text():
    text = said("A versão descrita aqui é a 0.1.2.", "Usamos a versão 0.1.6 e o Python 3.13.1.")
    assert "0.1.2 (Parte 0); 0.1.6 (Parte 1)" in text and "3.13" not in text
    assert said("Python versão 3.13.1.", "R versão 4.4.1.") == ""


def test_dates_of_the_collection_and_words_of_certainty():
    assert "abril 2024" in said("As buscas são de abril de 2024.", "Os dados foram coletados em março de 2021.", at=1)
    assert said("As buscas são de abril de 2024.", "A lei saiu em março de 2021.", at=1) == ""
    assert "provam" in said(("Conclusão", "conclusion", "Os resultados provam que isso funciona."))
    assert said(("Conclusão", "conclusion", "Os resultados não provam que isso funciona.")) == ""
    assert said(("Métodos", "methods", "Os resultados provam que isso funciona.")) == ""


# ------------------------------------------------------------------ through the review, the checklist and the export
@pytest.fixture
def project():
    return store.create("Artigo de teste", lang="pt_BR", mode="A", structure="empty")


def test_the_review_uses_them_and_a_conclusion_owes_sources(project):
    project.add_section("Introdução", "intro", CITED + "\n")
    end = project.add_section("Conclusão", "conclusion", "Pesquisas comprovam que o modelo é melhor. Os dados mostram o ganho.\n")
    refs = project.add_section("Referências", "custom", LIST + "\n\nPRADO, Rui. Um livro que o texto não cita. Editora, 2015\n")
    groups = rounds.run_round(project, end.id, NullProvider())["groups"]
    assert [g["excerpt"] for g in groups] == ["Pesquisas comprovam que o modelo é melhor."]
    groups = rounds.run_round(project, refs.id, NullProvider())["groups"]
    assert len(groups) == 1 and groups[0]["excerpt"].startswith("PRADO")
    items = {i["id"]: i for i in prepare.checklist(project)}
    assert items["loose"]["state"] == "check" and "digitadas" in items["loose"]["detail"]


def test_an_empty_section_is_said_in_plain_words(project):
    sec = project.add_section("Introdução", "intro", "")
    with pytest.raises(rounds.ReviewError, match="ainda está vazia"):
        rounds.run_round(project, sec.id, NullProvider())


def test_references_never_cited_and_warnings_before_the_export(project):
    project.save_references([{"id": k, "type": "book", "title": k, "author": [{"family": "S"}], "issued": {"date-parts": [[2020]]}}
                             for k in ("usada2020", "parada2020")])
    project.add_section("Introdução", "intro", "Sabe-se disso [@usada2020; @perdida2021]. TODO: rever.\n")
    project.add_section("Discussão", "discussion", "")
    items = {i["id"]: i["detail"] for i in prepare.checklist(project)}
    assert "@parada2020" in items["uncited"] and "@usada2020" not in items["uncited"]
    warned = " ".join(export.warnings(project))
    assert "@perdida2021" in warned and "Introdução" in warned and "Discussão" in warned


def test_a_book_with_editors_only_is_complete(project):
    project.save_references([{"id": "org2014", "type": "book", "title": "Livro", "editor": [{"family": "S"}],
                              "issued": {"date-parts": [[2014]]}}])
    project.add_section("Introdução", "intro", "Sabe-se disso [@org2014].\n")
    assert "partial" not in {i["id"] for i in prepare.checklist(project)}


def test_an_article_about_an_agency_does_not_declare_funding(project):
    sec = project.add_section("Introdução", "intro", "Os impostos financiam a CAPES e o CNPq, que financiam bolsas e programas.\n")
    assert "não diz nada" in {i["id"]: i["detail"] for i in prepare.checklist(project)}["funding"]
    project.write_section(sec.id, "Este trabalho recebeu apoio do CNPq.\n", "a")
    assert "Introdução" in {i["id"]: i["detail"] for i in prepare.checklist(project)}["funding"]
