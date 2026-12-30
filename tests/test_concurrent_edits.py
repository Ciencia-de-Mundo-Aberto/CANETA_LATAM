"""Slow tasks (a review, a download) must not undo what the author does on other pages meanwhile."""

from caneta import discovery
from caneta import project as store
from caneta.review import rounds


def test_review_keeps_what_the_author_did_meanwhile(fake, monkeypatch):
    proj = store.create("Artigo em revisão")
    intro, methods = proj.sections[1], proj.sections[2]
    proj.write_section(intro.id, "Os hidroides são animais coloniais comuns.", "autor")
    provider = fake(default={"parecer": "aprovar", "findings": []})
    answer = provider.complete

    def author_works_while_the_ai_answers(*args, **kwargs):
        page = store.load(proj.slug)
        page.data["authors"] = [{"name": "Ana Souza"}]
        page.data["journal"] = {"name": "Revista X"}
        page.save()
        page.set_state(methods.id, "approved")
        page.add_section("Agradecimentos", text="À equipe.")
        return answer(*args, **kwargs)

    monkeypatch.setattr(provider, "complete", author_works_while_the_ai_answers)
    rounds.run_round(proj, intro.id, provider, roles=["editor"])

    after = store.load(proj.slug)
    assert after.data["authors"] == [{"name": "Ana Souza"}]
    assert after.journal == {"name": "Revista X"}
    assert after.section(methods.id).state == "approved"
    assert after.sections[-1].title == "Agradecimentos"
    assert after.section(intro.id).state == "revising"


def test_section_approved_during_its_review_stays_approved(fake, monkeypatch):
    proj = store.create("Aprovada no meio")
    intro = proj.sections[1]
    proj.write_section(intro.id, "Os hidroides são animais coloniais comuns.", "autor")
    provider = fake(default={"parecer": "aprovar", "findings": []})
    answer = provider.complete

    def approve_meanwhile(*args, **kwargs):
        rounds.approve(store.load(proj.slug), intro.id)
        return answer(*args, **kwargs)

    monkeypatch.setattr(provider, "complete", approve_meanwhile)
    rounds.run_round(proj, intro.id, provider, roles=["editor"])
    assert store.load(proj.slug).section(intro.id).state == "approved"


def test_two_open_pages_keep_each_others_fields():
    slug = store.create("Duas abas").slug
    a, b = store.load(slug), store.load(slug)
    a.data["csl"] = "abnt"
    a.save()
    b.data["blind"] = True
    b.save()
    assert store.load(slug).data["csl"] == "abnt" and store.load(slug).data["blind"] is True


def test_completing_references_keeps_added_and_removed_ones(sample_refs, monkeypatch):
    proj = store.create("Referências")
    no_basis = [{"id": k, "type": "article-journal", "title": k, "DOI": f"10.1/{k}"} for k in ("a2020", "b2021")]
    proj.save_references(no_basis)

    def slow_abstract(client, doi):
        page = store.load(proj.slug)  # the author removes b2021 and adds another reference during the download
        page.save_references([r for r in page.references() if r["id"] not in ("b2021", sample_refs[0]["id"])]
                             + sample_refs)
        return "Um resumo.", "openalex"

    monkeypatch.setattr(discovery, "abstract_for_doi", slow_abstract)
    discovery.complete_references(proj)
    refs = {r["id"]: r for r in proj.references()}
    assert set(refs) == {"a2020", sample_refs[0]["id"]}
    assert refs["a2020"]["abstract"] == "Um resumo." and refs["a2020"]["caneta"]["abstract_source"] == "openalex"
