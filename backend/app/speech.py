"""Turn the text shown on screen into the text the voice should read.

- Pronunciation: known foreign terms are respelled (lexicon.py), then the tenant's own glossary on top.
- Abbreviations: "pl." becomes "például".
- Rhythm: every paragraph ends with sentence punctuation, so the voice pauses between paragraphs
  and after headings instead of running them together.
The on-screen text is never changed; this only runs right before synthesis.
"""

from __future__ import annotations

import re
from functools import lru_cache

from .lexicon import ABBREVIATIONS, HU_TERMS, SENTENCE_FINAL

_END_PUNCT = re.compile(r"[.!?…:;]['\"”’)\]»]*\s*$")
_SENTENCE_START = r"(?=\s*$|\s+[A-ZÁÉÍÓÖŐÚÜŰ])"


def _is_exact(key: str) -> bool:
    return any(c.isupper() or c.isdigit() for c in key)


def _alt(keys: list[str]) -> str:
    # longest first, so "pull request" wins over "pull"; a space matches any run of whitespace
    return "|".join(re.escape(k).replace(r"\ ", r"\s+") for k in sorted(keys, key=len, reverse=True))


@lru_cache(maxsize=64)
def _term_pattern(terms: tuple[tuple[str, str], ...]):
    table = dict(terms)
    exact = [k for k in table if _is_exact(k)]
    loose = [k for k in table if not _is_exact(k)]
    parts = []
    if exact:
        parts.append(f"(?P<cs>{_alt(exact)})")
    if loose:
        parts.append(f"(?i:(?P<ci>{_alt(loose)}))")
    if not parts:
        return None, {}
    # A Hungarian suffix may hang on a term with a hyphen: "IT-ben", "API-k".
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(parts) + r")(?P<suf>-[^\W\d_]+)?(?!\w)")
    lowered = {k.lower(): v for k, v in table.items() if not _is_exact(k)}
    return pattern, {"exact": {k: v for k, v in table.items() if _is_exact(k)}, "loose": lowered}


@lru_cache(maxsize=8)
def _abbrev_pattern(language: str):
    table = ABBREVIATIONS.get(language, {})
    if not table:
        return None
    return re.compile(r"(?<!\w)(?:" + _alt(list(table)) + r")(?=\s|,|;|\)|$)", re.IGNORECASE)


def _replace_terms(text: str, language: str, glossary: dict[str, str]) -> str:
    terms: dict[str, str] = dict(HU_TERMS) if language == "hu" else {}
    terms.update(glossary)  # the tenant's entries win
    pattern, tables = _term_pattern(tuple(sorted(terms.items())))
    if pattern is None:
        return text

    def sub(m: re.Match) -> str:
        spoken = tables["exact"][m.group("cs")] if m.group("cs") else tables["loose"][m.group("ci").lower().replace("\n", " ")]
        return spoken + (m.group("suf") or "")

    return pattern.sub(sub, text)


def _replace_abbreviations(text: str, language: str) -> str:
    pattern = _abbrev_pattern(language)
    if pattern is None:
        return text
    table = ABBREVIATIONS[language]

    def sub(m: re.Match) -> str:
        key = m.group(0).lower()
        spoken = table[key]
        ends_sentence = re.match(_SENTENCE_START, text[m.end():]) is not None
        return spoken + ("." if key in SENTENCE_FINAL and ends_sentence else "")

    return pattern.sub(sub, text)


def prepare(text: str, language: str, glossary: dict[str, str] | None = None, kind: str = "paragraph") -> str:
    """The text for the voice. `glossary` maps a term to how it should be spoken."""
    out = _replace_abbreviations(text, language)
    out = _replace_terms(out, language, glossary or {})
    paragraphs = [p.strip() for p in out.split("\n\n") if p.strip()]
    paragraphs = [p if _END_PUNCT.search(p) else p + "." for p in paragraphs]
    return " ".join(paragraphs)
