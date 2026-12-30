import pytest

from caneta import grounding
from caneta import project as store
from caneta.sections import StateError, guess_kind


def test_create_from_scratch_has_imrad_sections():
    proj = store.create("Hidroides do Nordeste", lang="pt_BR", mode="B")
    kinds = [s.kind for s in proj.sections]
    assert kinds == ["abstract", "intro", "methods", "results", "discussion", "conclusion"]
    assert proj.slug == "hidroides-do-nordeste"
    assert store.list_projects()[0].slug == proj.slug


def test_snapshots_approval_lock_and_delete_keep_history():
    proj = store.create("Teste", mode="B", structure="empty")
    sec = proj.add_section("Introdução")
    assert sec.kind == "intro"
    proj.write_section(sec.id, "versão 1", "autor")
    proj.write_section(sec.id, "versão 2", "autor")
    assert proj.read_section(sec.id) == "versão 2"
    assert len(proj.history(sec.id)) == 1  # snapshot of version 1
    proj.set_state(sec.id, "approved")
    with pytest.raises(StateError):
        proj.write_section(sec.id, "versão 3", "autor")
    proj.set_state(sec.id, "revising")
    proj.restore(sec.id, proj.history(sec.id)[-1]["file"])
    assert proj.read_section(sec.id) == "versão 1"
    proj.delete_section(sec.id)
    assert not proj.sections
    assert (proj.path / "history" / sec.id).is_dir()


def test_move_and_custom_sections():
    proj = store.create("Teste", mode="B", structure="empty")
    a = proj.add_section("Agradecimentos")
    b = proj.add_section("Resultados e Discussão")
    assert a.kind == "custom" and b.kind == "results"
    proj.move_section(b.id, -1)
    assert [s.id for s in proj.sections] == [b.id, a.id]


def test_guess_kind_multilingual():
    assert guess_kind("Materiales y Métodos") == "methods"
    assert guess_kind("Considerações finais") == "conclusion"
    assert guess_kind("Abstract") == "abstract"


def test_strip_unknown_keys_keeps_known_and_emails():
    text = "Como mostrado [@silva2023; @inventado2024], ver também @fake2020. Contato: a@b.com."
    out, removed = grounding.strip_unknown_keys(text, {"silva2023"})
    assert "[@silva2023]" in out and "inventado2024" not in out and "fake2020" not in out
    assert "a@b.com" in out
    assert removed == ["fake2020", "inventado2024"]


def test_citations_preserved_detects_dropped_keys():
    assert grounding.citations_preserved("A [@x] e [@y].", "A [@x].") == ["y"]


def test_check_section_flags():
    text = "Estudos mostram que a diversidade é maior no verão. Isso é citado [@desconhecido].\n\nE termina sem ponto"
    findings = grounding.check_section(text, "intro", known_keys=set())
    rules = {f["rule"] for f in findings}
    assert {"1", "3", "6"} <= rules


def test_own_work_sentences_need_no_citation():
    text = ("Este trabalho descreve a fauna de hidroides. Neste estudo, coletamos em 10 estações. "
            "We found 30 species. Estudos mostram que a riqueza aumenta no verão.")
    flagged = grounding.unsupported_claims(text)
    assert flagged == ["Estudos mostram que a riqueza aumenta no verão."]


def test_numbers_against_fulltext():
    para = "Silva encontrou 45 espécies [@silva], enquanto nós encontramos 30. Outro registrou 99 espécies [@silva]."
    out = grounding.check_numbers_against_fulltext(para, {"silva": "Registramos 45 espécies de hidroides."})
    assert len(out) == 1 and "99" in out[0]["descricao"]


def test_numbers_written_with_a_comma_are_checked():
    fulltexts = {"silva": "A altura foi de 47.5 cm em 1300 mudas, com 1 250 000 grãos e 12,5 % de perda."}

    def missing(sentence):
        return [f["descricao"] for f in grounding.check_numbers_against_fulltext(sentence, fulltexts)]

    assert not missing("A altura foi de 47,5 cm em 1.300 mudas [@silva].")
    assert not missing("Foram 1.250.000 grãos, com 12,50% de perda [@silva].")
    assert "45,3" in missing("A altura foi de 45,3 cm [@silva].")[0]
    assert "300" in missing("Foram usadas 300 mudas [@silva].")[0]  # 300 is not 1300
    assert "2,5" in missing("A perda foi de 2,5% [@silva].")[0]


def test_own_numbers_are_whole_numbers_too():
    sentence = "A taxa ficou em 30% no segundo ano."
    assert grounding.unsupported_claims(sentence, "taxa;130") == [sentence]
    assert grounding.unsupported_claims(sentence, "taxa;30,0") == []


REFS = [{"id": "souza2021", "author": [{"family": "Souza"}, {"family": "Lima"}], "issued": {"date-parts": [[2021]]}},
        {"id": "silva2020", "author": [{"family": "da Silva"}], "issued": {"date-parts": [[2020]]}}]


def test_loose_citations_are_found():
    text = (r"O custo é alto (Souza et al., 2021). Segundo Silva e Lima (2019), cai. Veja \citep[p. 3]{x,y}. "
            "Outros discordam (SOUZA; LIMA, 2020, p. 12; ver Rocha, 2018). Em Maceió (AL), no ano de 2021 (terceiro ano), "
            "foram 30 (n = 2020) e já citados [@souza2021].")
    assert grounding.loose_citations(text) == [
        "(Souza et al., 2021)", "Silva e Lima (2019)", r"\citep[p. 3]{x,y}"]
    assert grounding.loose_citations("Outros discordam (SOUZA; LIMA, 2020, p. 12).") == ["(SOUZA; LIMA, 2020, p. 12)"]


def test_section_check_points_out_loose_citations_and_the_key_to_use():
    text = "O custo é alto (Souza et al., 2021). Estudos mostram queda (Rocha, 2018)."
    found = [f for f in grounding.check_section(text, "intro", {"souza2021"}, refs=REFS) if f["rule"] == "11"]
    assert len(found) == 2
    assert "[@souza2021]" in found[0]["acao_sugerida"] and "[@chave]" in found[1]["acao_sugerida"]
    # the sentence has a citation, only a loose one: it is not also reported as having none
    assert not [f for f in grounding.check_section(text, "intro", set()) if f["rule"] == "3"]


def test_loose_citations_brought_by_a_model_are_tied_removed_or_marked():
    original = "O custo é alto (Rocha, 2018)."
    text = (r"O custo é alto (Rocha, 2018). O ganho é certo (Souza et al., 2021). Há quem negue (Inventado et al., 2022). "
            r"Já Silva (2020) concorda, e Fulano (2017) não. Fim \cite{souza2021} e \cite{nada}.")
    out, removed, marked = grounding.tie_citations(text, original, REFS)
    assert "(Rocha, 2018)" in out  # the author's own is left alone
    assert "O ganho é certo [@souza2021]." in out and "Há quem negue." in out
    assert "Já @silva2020 concorda, e Fulano (2017) [NÃO VERIFICADO] não." in out
    assert "Fim [@souza2021] e." in out
    assert removed == ["(Inventado et al., 2022)", r"\cite{nada}"] and marked == ["Fulano (2017)"]
