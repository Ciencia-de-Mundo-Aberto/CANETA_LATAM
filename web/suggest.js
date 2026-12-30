// Journal suggestion in the browser. Same steps, same data and same answer as src/caneta/suggest.py
// (tests/test_page.py compares the two). Nothing here talks to the network.

const MARKUP = new RegExp([
  String.raw`\\[pt]?cite[pt]?\*?(\[[^\]]*\])*\{[^}]*\}`,
  String.raw`\\(?:eq)?ref\{[^}]*\}|\\label\{[^}]*\}`,
  String.raw`\[@[^\]]*\]|@[\w:.-]+`,
  String.raw`\{[^{}]*=[^{}]*\}|\(#[^)]*\)`,
  String.raw`https?:\/\/\S+|\$[^$]*\$|<[^<>]*>`,
].join("|"), "g");
const HYPHENATED = /(\p{L})-[ \t]*\r?\n[ \t]*(\p{L})/gu;
const WORD = /\p{L}+/gu;

export function fold(text) {
  return text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
}

export class Language {
  constructor(data) {
    this.stop = new Set(`${data.stop} ${data.general}`.split(/\s+/));
    this.spelling = data.spelling.map(([from, to]) => [new RegExp(from, "g"), to]);
    this.suffixes = data.suffixes.split(" ");
    this.groups = new Map();
    this.cache = new Map();
    const stems = new Map();
    for (const line of data.groups) {
      const words = line.split(/\s+/);
      const name = `=${words[0]}`;
      for (const w of words) {
        if (!this.groups.has(w)) this.groups.set(w, name);
        const s = this.stem(w);
        if (!stems.has(s)) stems.set(s, new Set());
        stems.get(s).add(name);
      }
    }
    this.groupStems = new Map();
    for (const [s, names] of stems) if (names.size === 1 && s.length >= 6) this.groupStems.set(s, [...names][0]);
  }

  stem(word) {
    for (const [from, to] of this.spelling) word = word.replace(from, to);
    for (const s of this.suffixes) {
      if (word.endsWith(s) && word.length - s.length >= 4) {
        word = word.slice(0, -s.length);
        break;
      }
    }
    while (word.length > 5 && "aeious".includes(word.at(-1))) word = word.slice(0, -1);
    return word;
  }

  term(word) {
    if (this.groups.has(word)) return this.groups.get(word);
    if (!this.cache.has(word)) {
      const s = this.stem(word);
      this.cache.set(word, this.groupStems.get(s) ?? s);
    }
    return this.cache.get(word);
  }

  terms(text) {
    const clean = text.replace(MARKUP, " ").replace(HYPHENATED, "$1$2").normalize("NFC");
    const out = [];
    for (const typed of clean.match(WORD) ?? []) {
      const w = fold(typed);
      if (/^[a-z]{3,}$/.test(w) && !this.stop.has(w)) {
        const rest = [...typed].slice(1).join("");
        out.push([this.term(w), rest !== rest.toLowerCase() ? typed : typed.toLowerCase()]);
      }
    }
    return out;
  }
}

const byText = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
const round4 = (x) => Math.round(x * 1e4) / 1e4;

export class Index {
  constructor(list, language) {
    this.lang = new Language(language);
    this.meta = list.meta;
    this.journals = list.journals;
    this.idf = new Map(list.terms.map((t, i) => [t, list.idf[i] / 100]));
    this.postings = new Map();
    list.journals.forEach(({ profile }, j) => {
      let sum = 0;
      for (let i = 1; i < profile.length; i += 2) sum += profile[i] ** 2;
      const norm = Math.sqrt(sum) || 1;
      for (let i = 0; i < profile.length; i += 2) {
        const t = list.terms[profile[i]];
        if (!this.postings.has(t)) this.postings.set(t, []);
        this.postings.get(t).push([j, profile[i + 1] / norm]);
      }
    });
  }

  similarities(text) {
    const words = new Map();
    const counts = new Map();
    for (const [t, w] of this.lang.terms(text)) {
      if (!words.has(t)) words.set(t, w);
      counts.set(t, (counts.get(t) ?? 0) + 1);
    }
    const query = [];
    let sum = 0;
    for (const [t, c] of counts) {
      if (!this.idf.has(t)) continue;
      const x = (1 + Math.log(c)) * this.idf.get(t);
      query.push([t, x]);
      sum += x * x;
    }
    query.sort((a, b) => byText(a[0], b[0]));
    const norm = Math.sqrt(sum) || 1;
    const sims = new Map();
    const shared = new Map();
    for (const [t, x] of query) {
      for (const [j, w] of this.postings.get(t) ?? []) {
        const part = (x / norm) * w;
        sims.set(j, (sims.get(j) ?? 0) + part);
        if (!shared.has(j)) shared.set(j, []);
        shared.get(j).push([t, part]);
      }
    }
    return { sims, shared, words };
  }

  // {level: "good" | "weak" | "none" | "short", results: [...]}
  suggest(text, k = 5, accept = () => true) {
    const { sims, shared, words } = this.similarities(text);
    if (words.size < this.meta.min_terms) return { level: "short", results: [] };
    const { weak, good } = this.meta.thresholds;
    const rows = [];
    for (const [j, s] of sims) {
      const row = this.journals[j];
      if (row.status === "charges" || !accept(row) || shared.get(j).length < 2 || s < weak) continue;
      rows.push({ row, similarity: round4(s), shared: shared.get(j) });
    }
    rows.sort((a, b) => b.similarity - a.similarity || byText(a.row.id, b.row.id));
    const results = rows.slice(0, k).map(({ row, similarity, shared: s }) => ({
      ...row, similarity,
      words: s.sort((a, b) => b[1] - a[1] || byText(a[0], b[0])).slice(0, 6).map(([t]) => words.get(t)),
    }));
    const level = !results.length ? "none" : results[0].similarity >= good ? "good" : "weak";
    return { level, results };
  }
}
