"""Journal list (from DOAJ), suggestions, and the check of fees in the app. No network: the DOAJ
file, the articles and the abstracts in fixtures/journals are invented."""

import csv
import importlib.util
import io
import json
import re
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from caneta import config, journals, suggest
from caneta import project as store
from caneta.app import create_app

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures" / "journals"
WATER = ("Cianobactérias em açudes do Ceará na seca. Avaliação da água de reservatórios do semiárido: fósforo, "
         "turbidez e cianobactérias em açudes durante a seca prolongada.")


def script(name):
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.pop(0)


uj = script("update_journals")


def example(csv_text=None, articles=True, **kw):
    text = csv_text or (FIX / "doaj.csv").read_text(encoding="utf-8")
    return uj.build(text, "2026-12-30", uj.read_articles(FIX / "articles.jsonl", set()) if articles else None, **kw)


@pytest.fixture
def index(monkeypatch):
    ix = suggest.Index(example())
    monkeypatch.setattr(suggest, "index", lambda: ix)
    return ix


def abstracts():
    return [json.loads(x) for x in (FIX / "abstracts.jsonl").read_text(encoding="utf-8").splitlines()]


# ------------------------------------------------------------------ the list
def test_only_journals_without_any_fee_enter():
    ids = {j["id"] for j in example()["journals"]}
    assert "9990-0001" in ids and "9990-0003" in ids
    assert "9990-0007" not in ids  # publication fee
    assert "9990-0008" not in ids  # other fees
    assert "9990-0011" not in ids  # continued by another title
    assert "9990-0009" not in ids  # neither from the region nor accepting pt/es
    assert "9990-0010" in ids      # from France, accepts Spanish


def test_a_journal_with_unknown_fees_is_not_called_free():
    rows = list(csv.DictReader(io.StringIO((FIX / "doaj.csv").read_text(encoding="utf-8"))))
    rows[0]["Has other fees"] = ""
    out = io.StringIO()
    w = csv.DictWriter(out, rows[0].keys())
    w.writeheader()
    w.writerows(rows)
    assert "9990-0001" not in {j["id"] for j in example(out.getvalue())["journals"]}


def test_each_journal_says_where_and_when_its_fees_were_checked():
    data = example()
    by = {j["id"]: j for j in data["journals"]}
    water = by["9990-0001"]
    assert water["status"] == "doaj" and water["checked"] == "2026-12-30" and water["reviewed"] == "2024-05-02"
    assert water["languages"] == ["pt", "en"] and water["weeks"] == 16 and water["guidelines"].endswith("/normas")
    assert by["9990-0003"]["issn"] == ["9990-0003", "9991-0003"]
    curated = [j for j in data["journals"] if j.get("curated")]
    assert len(curated) == 118
    for j in curated:  # none is in the example CSV: DOAJ evidence no longer holds, the journal's own word does
        assert j["status"] == ("unconfirmed" if "doaj.org" in j["evidence"] else "journal")
    assert data["meta"]["confirmed"] == 7


def test_a_curated_journal_found_in_doaj_keeps_its_template_and_qualis():
    liinc = "1808-3536"
    text = (FIX / "doaj.csv").read_text(encoding="utf-8").replace("9990-0001", liinc)
    row = next(j for j in example(text)["journals"] if j["id"] == liinc)
    assert row["status"] == "doaj" and row["qualis"] == "A1" and row["curated"].endswith("Liinc_em_Revista")


def test_a_curated_journal_outside_the_region_is_still_checked_in_doaj():
    # from France and only in English: out of scope for the list, but it is in the curated index
    text = (FIX / "doaj.csv").read_text(encoding="utf-8").replace("9990-0009", "2589-5486")
    row = next(j for j in example(text)["journals"] if j["id"] == "2589-5486")
    assert row["curated"].endswith("Algebraic_Combinatorics") and row["status"] == "doaj" and row["checked"] == "2026-12-30"


def test_a_curated_journal_that_starts_to_charge_is_never_suggested():
    text = (FIX / "doaj.csv").read_text(encoding="utf-8").replace("9990-0007", "1808-3536")
    ix = suggest.Index(example(text))
    assert next(j for j in ix.journals if j["id"] == "1808-3536")["status"] == "charges"
    found = ix.suggest("Comunicação científica, cientometria, bibliometria e políticas de informação: produção e "
                       "circulação do conhecimento em bibliotecas digitais e arquivos.", k=50)
    assert found["results"] and "1808-3536" not in {r["id"] for r in found["results"]}


def test_update_refuses_a_changed_or_shrunken_file(tmp_path, capsys):
    out = tmp_path / "list.json"
    bad = tmp_path / "bad.csv"
    bad.write_text((FIX / "doaj.csv").read_text(encoding="utf-8").replace("Has other fees", "Fees"), encoding="utf-8")
    assert uj.main(["--csv", str(bad), "--csv-date", "2026-12-30", "--out", str(out)]) == 1
    assert "Has other fees" in capsys.readouterr().err and not out.exists()
    out.write_text(json.dumps({"meta": {"journals": 9000}}), encoding="utf-8")
    good = ["--csv", str(FIX / "doaj.csv"), "--csv-date", "2026-12-30", "--out", str(out)]
    assert uj.main(good) == 1 and json.loads(out.read_text(encoding="utf-8"))["meta"]["journals"] == 9000
    assert uj.main([*good, "--allow-smaller"]) == 0
    assert uj.main(["--csv", str(FIX / "doaj.csv"), "--out", str(out)]) == 1  # a list needs its date


def test_articles_set_apart_for_the_measure_stay_out_of_the_profiles():
    arts = uj.read_articles(FIX / "articles.jsonl", {"exemplo-1", "10.9999/exemplo.2"})
    assert "9990-0001" not in arts and len(arts["9990-0002"]) == 2


def test_the_shipped_list_is_consistent():
    ix = suggest.index()
    assert not ix.meta["sample"], "example data must not ship"
    ids = [j["id"] for j in ix.journals]
    assert len(ids) == len(set(ids)) >= 118
    for j in ix.journals:
        assert j["status"] in ("doaj", "journal", "unconfirmed", "charges") and j["evidence"] and j["checked"]
        assert all(0 <= i < len(ix.vocab) for i in j["profile"][::2])
    assert {j["curated"] for j in ix.journals if j.get("curated")} == {r["id"] for r in journals.load_index()}


# ------------------------------------------------------------------ the suggestion
def test_finds_the_journal_that_published_each_example(index):
    for t in abstracts():
        found = index.suggest(f"{t['title']}\n{t['abstract']}")
        assert found["results"][0]["id"] == t["journal_id"], t["title"]


@pytest.mark.parametrize("words", [
    "educação educación education", "produção producción production", "hidroides hydroids", "água agua water",
    "aquífero acuífero aquifer", "arquitetura arquitectura architecture", "concreto hormigón concrete",
    "enfermagem enfermería nursing", "aprendizagem aprendizaje learning", "florestal forestal forest",
])
def test_the_three_languages_meet_in_one_term(words):
    assert len({t for t, _ in suggest.language().terms(words)}) == 1


def test_words_that_only_look_alike_stay_apart():
    # five-letter prefixes used to join these ("arqui", "colon")
    for a, b in [("arquivos", "arquitetura"), ("colonizam", "colonial"), ("marinho", "marido"), ("português", "portuário")]:
        (x, _), (y, _) = suggest.language().terms(f"{a} {b}")
        assert x != y, (a, b)


def test_markup_and_words_of_any_abstract_do_not_count():
    terms = suggest.language().terms("Acesso aberto [@silva2023] (Seção [2](#sec:x){reference-type=\"ref\"}) \\cite{x} "
                                     "https://example.org $x^2$ <b>solo</b> resultados mostram educa-\nção")
    assert [w for _, w in terms] == ["acesso", "aberto", "seção", "solo", "educação"]


def test_says_when_nothing_is_close(index):
    assert index.suggest("Água.") == {"level": "short", "results": []}
    far = index.suggest("Partituras barrocas para alaúde, ornamentação, contraponto, afinação, cravo, sopros, corais, "
                        "regência e madrigais italianos.", accept=lambda r: r["id"].startswith("9990"))
    assert far == {"level": "none", "results": []}


def test_qualis_and_status_do_not_change_the_order(index):
    text = "Práticas de lectura y escritura bilingüe en escuelas rurales, currículo y formación de maestros indígenas."
    before = [(r["id"], r["similarity"]) for r in index.suggest(text, 10)["results"]]
    for j in index.journals:
        j["qualis"] = "A1" if j["id"] not in dict(before) else "C"
    assert [(r["id"], r["similarity"]) for r in index.suggest(text, 10)["results"]] == before


def test_reasons_are_words_the_author_typed(index):
    words = index.suggest(WATER)["results"][0]["words"]
    assert "cianobactérias" in words and all(w.lower() in WATER.lower() for w in words)


# ------------------------------------------------------------------ the app
@pytest.fixture
def client(index):
    c = TestClient(create_app(token="tok"))
    c.get("/auth", params={"t": "tok"})
    return c


@pytest.fixture
def proj():
    p = store.create("Cianobactérias em açudes", lang="pt_BR", mode="B", structure="imrad")
    p.write_section(next(s.id for s in p.sections if s.kind in ("abstract", "intro")), WATER, "autor")
    return p


def doaj_answers(monkeypatch, **status):
    """status: issn → (has_apc, has_other_charges) or None when DOAJ does not list it."""
    from latam_oa_mcp import server

    asked = []

    async def lookup(client, issns):
        asked.extend(issns)
        now = time.time()
        out = {}
        for i in issns:
            s = status.get("i" + i.replace("-", "_"), (False, False))
            out[i] = {"checked": now, "journal": s and {"has_apc": s[0], "has_other_charges": s[1]}, "diamond": None}
        return out

    monkeypatch.setattr(server, "_diamond_lookup", lookup)
    return asked


def test_journal_page_shows_reason_proof_and_qualis_as_information(client, proj):
    html = client.get(f"/p/{proj.slug}/journal").text
    assert "Exemplo de Recursos Hídricos" in html and "Gratuita, conferida no DOAJ em 30/12/2026" in html
    assert "Por que esta:" in html and "cianobactérias" in html
    assert "/journal/status?id=9990-0001" in html
    named = client.get(f"/p/{proj.slug}/journal", params={"q": "liinc"}).text
    assert "Qualis A1 (2021-2024), só informativo" in named and "o que a revista diz sobre taxas" in named


def test_journal_page_admits_that_nothing_is_close(client):
    p = store.create("Partituras barrocas para alaúde", mode="B", structure="imrad")
    p.write_section(next(s.id for s in p.sections if s.kind == "intro"),
                    "Zarabanda, pavana, galharda, tiorba, alaúde, cravo, viola da gamba, basso ostinato e retórica.", "autor")
    assert "Não achei revista próxima" in client.get(f"/p/{p.slug}/journal").text
    empty = store.create("Rascunho", mode="B", structure="imrad")
    assert "Escreva o resumo" in client.get(f"/p/{empty.slug}/journal").text


def test_doaj_is_asked_only_about_issns_and_updates_each_journal(client, proj, monkeypatch):
    asked = doaj_answers(monkeypatch, i9990_0002=(True, False), i9990_0004=None, i1808_3536=None)
    html = client.get(f"/p/{proj.slug}/journal/status?id=9990-0001&id=9990-0002&id=9990-0004&id=1808-3536&id=nada").text
    assert set(asked) == {"9990-0001", "9990-0002", "9990-0004", "1808-3536"}
    part = {m[0]: m[1] for m in re.findall(r'<span id="found-([\dX-]+)"[^>]*>(.*?)</span>\s*</span>', html, re.S)}
    assert "conferida no DOAJ em " + time.strftime("%d/%m/%Y") in part["9990-0001"]
    assert "cobra" in part["9990-0002"]
    assert "não confirmada" in part["9990-0004"]            # it left DOAJ
    assert "A revista diz que é gratuita" in part["1808-3536"]  # its own site is the evidence


def test_without_doaj_the_dated_list_stands(client, proj, monkeypatch):
    from latam_oa_mcp import server

    async def down(client, issns):
        raise OSError("sem rede")

    monkeypatch.setattr(server, "_diamond_lookup", down)
    html = client.get(f"/p/{proj.slug}/journal/status?id=9990-0001").text
    assert "O DOAJ não respondeu agora" in html and "hx-swap-oob" not in html


def test_choosing_a_journal_and_reading_an_old_choice(client, proj):
    r = client.post(f"/p/{proj.slug}/journal", data={"journal_id": "9990-0001"})
    assert r.headers["HX-Redirect"].endswith("/export")  # no template on the list: nothing to download
    chosen = store.load(proj.slug).journal
    assert chosen["name"] == "Exemplo de Recursos Hídricos" and chosen["status"] == "doaj" and chosen["checked"]
    old = next(r for r in journals.load_index() if r["journal"] == "Liinc em Revista")
    assert journals.get(old["id"])["name"] == "Liinc em Revista"  # id stored by projects made up to version 0.1.11
    files = [t["file"] for t in journals.template_sources("1808-3536")]
    assert "LIINC_Template_2025_v2.docx" in files and files == [t["file"] for t in journals.template_sources(old["id"])]


def test_the_three_interface_languages_have_the_same_texts():
    keys = {lang: json.loads((ROOT / "src/caneta/locales" / f"{lang}.json").read_text(encoding="utf-8")).keys()
            for lang in config.LANGS}
    assert keys["pt_BR"] == keys["es"] == keys["en"]
