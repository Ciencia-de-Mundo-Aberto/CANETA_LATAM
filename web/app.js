// The page: reads the text, loads the two data files from this same site, and lists the journals.
import { Index } from "./suggest.js";

const $ = (id) => document.getElementById(id);
const t = JSON.parse($("texts").textContent);
const { root, version, bytes } = document.body.dataset;
const lang = document.documentElement.lang;
const countryNames = new Intl.DisplayNames([lang], { type: "region" });
const languageNames = new Intl.DisplayNames([lang], { type: "language" });
const FIRST = 5;
const MORE = 15;
let loading = null;
let shown = FIRST;

const fill = (text, values) => text.replace(/\{(\w+)\}/g, (_, k) => values[k]);
const day = (iso) => {
  const [y, m, d] = iso.split("-");
  return lang === "en" ? iso : `${d}/${m}/${y}`;
};
const name = (names, code) => (/^[a-z]{2}$/i.test(code) ? names.of(code) : code);

function el(tag, content, attributes = {}) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attributes)) node.setAttribute(k, v);
  for (const part of [content].flat()) if (part) node.append(part);
  return node;
}

function link(url, label) {
  return /^https?:\/\//.test(url) ? el("a", label, { href: url, target: "_blank", rel: "noopener noreferrer" }) : null;
}

async function readJSON(file, progress) {
  const response = await fetch(`${root}${file}?v=${version}`);
  if (!response.ok) throw new Error(`${file}: ${response.status}`);
  if (!progress || !response.body) return response.json();
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let text = "";
  let got = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    got += value.length;
    text += decoder.decode(value, { stream: true });
    progress(Math.min(99, Math.round((100 * got) / bytes)));
  }
  return JSON.parse(text + decoder.decode());
}

// The list starts to load when the author touches the text box, so that the answer comes at once.
function load() {
  loading ??= Promise.all([readJSON("list.json", (p) => { $("go").dataset.progress = `${p}%`; }), readJSON("language.json")])
    .then(([list, language]) => new Index(list, language))
    .catch((error) => { loading = null; throw error; });
  return loading;
}

function fact(label, value) {
  return value ? el("div", [el("dt", label), el("dd", value)]) : null;
}

function card(j) {
  const status = fill(t[`free_${j.status}`], { day: day(j.checked) });
  const facts = el("dl", [
    fact(t.languages, j.languages.map((l) => name(languageNames, l)).join(", ")),
    fact(t.weeks, j.weeks && fill(t.weeks_value, { n: j.weeks })),
    fact(t.review, j.review.split(", ").map((r) => t.reviews[r]).filter(Boolean).join("; ")),
    fact(t.topics, j.keywords.join(", ")),
    fact(t.qualis, j.qualis && j.qualis_years && fill(t.qualis_value, { stratum: j.qualis, years: j.qualis_years })),
  ]);
  const links = [link(j.url, t.site), link(j.guidelines, t.guidelines),
    link(j.evidence, j.evidence.includes("//doaj.org/") ? t.evidence_doaj : t.evidence_journal)];
  return el("li", [
    el("h3", j.name),
    el("p", `${j.publisher}, ${name(countryNames, j.country)}`, { class: "who" }),
    el("p", status, { class: `free ${j.status}` }),
    el("p", [el("strong", t.why), ` ${j.words.join(", ")}`]),
    facts,
    el("p", links, { class: "links" }),
  ]);
}

function show(index, move) {
  const regions = { la: ["la"], ib: ["la", "ib"], all: null }[$("region").value];
  const accepts = $("accepts").value;
  const { level, results } = index.suggest($("text").value, MORE, (j) =>
    (!regions || regions.includes(j.region)) && (!accepts || j.languages.includes(accepts)));
  $("found-title").textContent = t[`found_${level}`];
  $("found-note").textContent = { good: t.good_note, weak: t.weak_note, none: t.none_note, short: t.short_note }[level] ?? "";
  $("filters").hidden = level === "short";
  $("results").replaceChildren(...results.slice(0, shown).map(card));
  $("more").hidden = results.length <= shown;
  $("found").hidden = false;
  if (move) $("found-title").focus();
}

async function run(move) {
  const button = $("go");
  button.setAttribute("aria-busy", "true");
  button.textContent = t.loading;
  try {
    show(await load(), move);
  } catch {
    $("found-title").textContent = t.load_error;
    $("found-note").textContent = "";
    $("results").replaceChildren();
    $("filters").hidden = $("more").hidden = true;
    $("found").hidden = false;
  }
  button.removeAttribute("aria-busy");
  button.textContent = t.submit;
}

$("ask").addEventListener("submit", (event) => {
  event.preventDefault();
  shown = FIRST;
  run(true);
});
$("example").addEventListener("click", () => {
  $("text").value = t.example_text;
  shown = FIRST;
  run(true);
});
$("text").addEventListener("focus", () => load().catch(() => {}), { once: true });
for (const id of ["region", "accepts"]) $(id).addEventListener("change", () => run(false));
$("more").addEventListener("click", () => {
  shown = MORE;
  run(false);
});
