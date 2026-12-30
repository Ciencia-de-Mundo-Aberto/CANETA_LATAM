"""What a journal asks for, read from the author guidelines the author pastes.

Plain patterns in Portuguese, Spanish and English, no AI: each limit comes with the sentence it was read in, and
the author corrects what was misread before it counts."""

from __future__ import annotations

import re

from .sections import fold

NUMBER_WORDS = {w: n for n, words in enumerate(
    ("um uma uno una one", "dois duas dos two", "tres three", "quatro cuatro four", "cinco five", "seis six",
     "sete siete seven", "oito ocho eight", "nove nueve nine", "dez diez ten"), 1) for w in words.split()}
_N = rf"(\d{{1,3}}(?:[. ]\d{{3}})+|\d+|{'|'.join(NUMBER_WORDS)})"
_TO = r"(?:\s*(?:-|–|a|e|y|o|ou|to|and|or|ate|hasta)\s*(?:(?:o |um |un |a |no )?(?:maximo|max\.?)(?: de| of)?\s*)?)"
RANGE = rf"\b{_N}(?:\s*\([^)]*\))?(?:{_TO}{_N}\b(?:\s*\([^)]*\))?)?"
WORDS = re.compile(rf"{RANGE}\s*(palavras|palabras|words)(?![- ]?(?:chave|clave))")
CHARS = re.compile(rf"{RANGE}\s*(?:mil )?(caracteres|characters|toques)")
KEYWORD = r"(?:palavras[- ]?chaves?|palabras[- ]?claves?|key[- ]?words?|descritores|descriptores|unitermos)"
KEYWORDS = (re.compile(rf"{RANGE}\s*(?:\w+\s+)?{KEYWORD}"), re.compile(rf"{KEYWORD}[^.;\d]{{0,60}}?{RANGE}"))
MINIMUM = re.compile(r"(no minimo|minimo de|ao menos|pelo menos|al menos|como minimo|at least|minimum of|a partir de)\s*$")
TOPICS = {"keywords": KEYWORD, "abstract": r"\b(?:resumos?|resumen(?:es)?|abstracts?|summary)\b",
          "title": r"\b(?:titulos?|titles?)\b",
          "total": r"\b(?:artigos?|articulos?|articles?|manuscritos?|manuscripts?|trabalhos?|trabajos?|papers?|textos?|"
                   r"extensao|extension|length|submissoes|submissions?)\b",
          "other": r"\b(?:resenhas?|resenas?|reviews?|notas?|cartas?|letters?|editorial|legendas?|captions?|citac\w+|"
                   r"ensaios?|entrevistas?|biografi\w+|biograph\w+)\b"}
LANGUAGES = {"pt": r"\b(?:portugues|portuguese)\b", "es": r"\b(?:espanhol|espanol|castelhano|castellano|spanish)\b",
             "en": r"\b(?:ingles|english)\b"}
BLIND = re.compile(r"\b(?:duplo[- ]?ceg[oa]|dupla[- ]?ceg[oa]|as cegas|doble[- ]?ciego|double[- ]?(?:blind|anonymous)|"
                   r"blind review|anonimat\w+|sem identificacao d[oe]s? autor\w*|sin identificacion de)\b")
STATEMENTS = {
    "funding": r"\b(?:financiamento|financiacion|financiamiento|funding|fomento|agencias? financiador\w+)\b",
    "conflict": r"\b(?:conflitos? de interesses?|conflictos? de intere\w+|(?:conflicts?|competing) (?:of )?interests?)\b",
    "data": r"\b(?:disponibilidade (?:de|dos) dados|disponibilidad de (?:los )?datos|data availability|dados de pesquisa)\b",
    "ethics": r"\b(?:comite de etica|comissao de etica|aprovacao etica|aprobacion etica|ethics (?:committee|approval)|caae)\b",
    "contributions": r"\b(?:contribuic\w+ d[oae]s? autor\w*|contribuciones? de (?:los )?autor\w*|author contributions?|credit)\b",
    "ai_use": r"\b(?:inteligencia artificial|artificial intelligence|uso de ia|ia generativa|generative ai|chatgpt)\b",
    "orcid": r"\borcid\b"}
LIMITS = ("title_words", "abstract_min_words", "abstract_words", "abstract_chars", "keywords_min", "keywords_max",
          "total_words", "total_chars")


def _value(token: str | None) -> int | None:
    if not token:
        return None
    return NUMBER_WORDS.get(token) or int(re.sub(r"\D", "", token))


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"\n+|(?<=[.;])\s+(?=[^\W\d_])", text) if s.strip()]


def _topic(sentence: str, end: int, previous: str) -> str:
    """The subject a number refers to: the closest one named before it, in the sentence or in the heading above."""
    named = [(m.start(), topic) for topic, words in TOPICS.items() for m in re.finditer(words, sentence[:end])]
    named = [(at, t) for at, t in named if not (t == "total" and re.search(r"\b(?:do|del|da|of the)\s$", sentence[:at]))]
    if named:  # "o resumo do artigo" is about the abstract
        return max(named)[1]
    after = re.match(rf"[^.,;]{{0,25}}?({TOPICS['abstract']}|{TOPICS['title']}|{TOPICS['total']})", sentence[end:])
    if after:
        return next(t for t in ("abstract", "title", "total") if re.search(TOPICS[t], after.group(1)))
    return previous


def read(text: str) -> dict:
    """{"limits": {...}, "languages": [...], "blind": bool, "statements": [...], "found": {field: sentence}}."""
    limits: dict[str, int] = {}
    found: dict[str, str] = {}
    languages: list[str] = []
    previous = "other"

    def put(field: str, value: int | None, sentence: str) -> None:
        if value and field not in limits:
            limits[field] = value
            found[field] = sentence

    for original in _sentences(text):
        s = fold(original)
        for pattern in KEYWORDS:
            m = pattern.search(s)
            if m:
                low, high = _value(m.group(1)), _value(m.group(2))
                if high and low < high <= 15:
                    put("keywords_min", low, original)
                    put("keywords_max", high, original)
                elif not high and low <= 15:
                    put("keywords_min" if MINIMUM.search(s[: m.start(1)]) else "keywords_max", low, original)
                break
        for pattern, unit in ((WORDS, "words"), (CHARS, "chars")):
            for m in pattern.finditer(s):
                topic = _topic(s, m.start(), previous)
                low, high = _value(m.group(1)), _value(m.group(2))
                if topic not in ("abstract", "title", "total") or (high or low) < 5:
                    continue
                if topic == "title" and unit == "chars":
                    continue
                least = bool(MINIMUM.search(s[: m.start(1)])) and not high
                if (high or least) and topic == "abstract" and unit == "words":
                    put("abstract_min_words", low, original)
                if not least:
                    put(f"{topic}_{unit}", high or low, original)
        if re.search(TOPICS["abstract"], s) or re.search(KEYWORD, s):
            for lang, words in LANGUAGES.items():
                if re.search(words, s) and lang not in languages:
                    languages.append(lang)
                    found.setdefault("languages", original)
        if len(s.split()) <= 6:  # a heading: "Resumo", "3. Extensão"
            named = [t for t, words in TOPICS.items() if re.search(words, s)]
            previous = named[0] if named else "other"
    whole = fold(text)
    if BLIND.search(whole):
        found["blind"] = next((o for o in _sentences(text) if BLIND.search(fold(o))), "")
    return {"limits": limits, "languages": languages, "blind": bool(BLIND.search(whole)),
            "statements": [k for k, words in STATEMENTS.items() if re.search(words, whole)], "found": found}
