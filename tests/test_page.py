"""The web page: same answer as the app, nothing loaded from other sites, three languages. No network."""

import json
import re
import shutil
import subprocess
from html.parser import HTMLParser

import pytest
from test_journals import ROOT, abstracts, example, script

from caneta import journals, suggest


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_the_web_page_gives_the_same_answer_as_the_app(tmp_path):
    data = tmp_path / "list.json"
    data.write_text(json.dumps(example()), encoding="utf-8")
    texts = [f"{t['title']}\n{t['abstract']}" for t in abstracts()]
    texts += [f"{r['escopo']} {r['temas_principais']}" for r in journals.load_index()[::4]]
    texts += ["", "Educa-\nção em ﬁnanças \\cite{a} [@b] LGPD naïve ESTÁGIO " * 3]
    code = f"""
      import fs from "node:fs"; import {{ Index }} from {json.dumps((ROOT / "web" / "suggest.js").as_uri())};
      const read = (p) => JSON.parse(fs.readFileSync(p, "utf8"));
      const ix = new Index(read({json.dumps(str(data))}), read({json.dumps(str(suggest.LANGUAGE))}));
      console.log(JSON.stringify(read({json.dumps(str(tmp_path / "texts.json"))}).map((t) => ix.suggest(t, 10))));"""
    (tmp_path / "texts.json").write_text(json.dumps(texts), encoding="utf-8")
    (tmp_path / "run.mjs").write_text(code, encoding="utf-8")
    out = subprocess.run(["node", str(tmp_path / "run.mjs")], capture_output=True, encoding="utf-8", check=True).stdout
    ix = suggest.Index(example())
    for text, js in zip(texts, json.loads(out), strict=True):
        py = ix.suggest(text, 10)
        assert js["level"] == py["level"], text
        assert [(r["id"], r["words"]) for r in js["results"]] == [(r["id"], r["words"]) for r in py["results"]], text
        assert [r["similarity"] for r in js["results"]] == pytest.approx([r["similarity"] for r in py["results"]], abs=2e-4)


class Addresses(HTMLParser):
    def __init__(self):
        super().__init__()
        self.loads, self.links, self.ids = [], [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.ids += [a["id"]] if "id" in a else []
        if tag in ("script", "img", "iframe") and a.get("src"):
            self.loads.append(a["src"])
        elif tag == "link" and a.get("rel") in ("stylesheet", "icon"):
            self.loads.append(a["href"])
        elif tag == "a":
            self.links.append(a["href"])
        assert not any(k.startswith("on") for k in a), "inline handlers are blocked by the page's policy"


def test_the_page_loads_nothing_from_other_sites(tmp_path):
    site = tmp_path / "site"
    data = tmp_path / "list.json"
    data.write_text(json.dumps(example(sample=True)), encoding="utf-8")
    script("build_site").build(site, data)
    for path in ("index.html", "es/index.html", "en/index.html"):
        html = (site / path).read_text(encoding="utf-8")
        p = Addresses()
        p.feed(html)
        assert "default-src 'none'" in html and "connect-src 'self'" in html
        for url in p.loads:
            assert "//" not in url and ((site / path).parent / url.split("?")[0]).resolve().is_file(), url
        assert any(u.endswith("/CANETA_LATAM/releases/latest") for u in p.links)
        used = set(re.findall(r'\$\("([\w-]+)"\)', (site / "app.js").read_text(encoding="utf-8")))
        assert used <= set(p.ids), used - set(p.ids)
        assert len(p.ids) == len(set(p.ids)) and "{n}" not in html.split('id="texts"')[0]
    pt = (site / "index.html").read_text(encoding="utf-8")
    assert "Quer o revisor franco?" in pt and "dados de exemplo" in pt
    assert "300 resumos" in pt and "32%" in pt, "the page says how often the suggestion is right"
    for name in ("app.js", "suggest.js", "style.css"):
        text = (site / name).read_text(encoding="utf-8")
        assert not re.search(r"https?://[a-z]", text) and "innerHTML" not in text and "localStorage" not in text


def test_the_page_can_say_how_the_journals_review():
    texts = json.loads((ROOT / "web" / "texts.json").read_text(encoding="utf-8"))["pt"]["reviews"]
    ways = [r for j in suggest.index().journals for r in j["review"].split(", ") if r]
    assert sum(r in texts for r in ways) > 0.98 * len(ways)


def test_page_texts_match_in_the_three_languages():
    texts = json.loads((ROOT / "web" / "texts.json").read_text(encoding="utf-8"))
    for other in ("es", "en"):
        assert texts[other].keys() == texts["pt"].keys()
        for k, v in texts["pt"].items():
            if isinstance(v, str):
                assert set(re.findall(r"{\w+}", v)) == set(re.findall(r"{\w+}", texts[other][k])), k
