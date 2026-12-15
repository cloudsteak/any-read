"""Split a document into chunks a speech request can take.

Chunks follow the document's structure, so the voice gets a natural rhythm:
- a heading is its own chunk (kind "heading"), so it is read as a title with a longer pause after it;
- paragraphs inside a chunk stay separated by a blank line (they are never glued into one flat string);
- a chunk ends at a sentence end, and a sentence is not cut after an abbreviation such as "pl." or "e.g.".
`pause_ms` is how long the player waits after the chunk before the next one starts.
"""

from __future__ import annotations

import re
from typing import TypedDict

PAUSE_HEADING_MS = 900
PAUSE_PARAGRAPH_MS = 550
PAUSE_MID_MS = 150

_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
# A "sentence" that ends in one of these is an abbreviation, not the end of a sentence.
_ABBREVIATIONS = {
    "pl.", "stb.", "kb.", "ill.", "ún.", "vö.", "ld.", "ca.", "dr.", "prof.", "ifj.", "id.", "sz.", "u.",
    "e.g.", "i.e.", "etc.", "vs.", "mr.", "mrs.", "ms.", "approx.", "no.", "fig.", "cf.",
}
_HEADING_MAX_CHARS = 80


class Chunk(TypedDict):
    text: str
    kind: str  # "heading" | "paragraph"
    pause_ms: int


def _size(text: str) -> int:
    return len(text.encode("utf-8"))


def _is_abbreviation(piece: str) -> bool:
    last = piece.rsplit(None, 1)[-1].lower() if piece.split() else ""
    if last in _ABBREVIATIONS:
        return True
    return len(last) == 2 and last[0].isalpha() and last[1] == "."  # an initial: "J."


def sentences(paragraph: str) -> list[str]:
    out: list[str] = []
    for piece in _SENTENCE_END.split(paragraph):
        if out and _is_abbreviation(out[-1]):
            out[-1] = f"{out[-1]} {piece}"
        else:
            out.append(piece)
    return out


def looks_like_heading(paragraph: str) -> bool:
    """A short single line without sentence punctuation at the end: "2. Az eredmények", "Összefoglalás"."""
    if "\n" in paragraph or len(paragraph) > _HEADING_MAX_CHARS or len(paragraph) < 2:
        return False
    if re.search(r"[.!?…,;:]$", paragraph):
        return False
    return len(paragraph.split()) <= 12 and any(c.isalpha() for c in paragraph)


def _split_long(sentence: str, max_bytes: int) -> list[str]:
    pieces: list[str] = []
    current = ""
    for word in sentence.split():
        candidate = f"{current} {word}".strip()
        if _size(candidate) <= max_bytes:
            current = candidate
            continue
        if current:
            pieces.append(current)
        while _size(word) > max_bytes:  # one "word" longer than the limit
            cut = len(word)
            while cut > 1 and _size(word[:cut]) > max_bytes:
                cut -= 1
            pieces.append(word[:cut])
            word = word[cut:]
        current = word
    if current:
        pieces.append(current)
    return pieces


def split_document(text: str, max_bytes: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    current = ""  # paragraphs of the chunk being built, joined by a blank line

    def flush(pause: int) -> None:
        nonlocal current
        if current:
            chunks.append({"text": current, "kind": "paragraph", "pause_ms": pause})
            current = ""

    for paragraph in (" ".join(p.split()) for p in text.split("\n\n")):
        if not paragraph:
            continue
        if looks_like_heading(paragraph) and _size(paragraph) <= max_bytes:
            flush(PAUSE_PARAGRAPH_MS)
            chunks.append({"text": paragraph, "kind": "heading", "pause_ms": PAUSE_HEADING_MS})
            continue
        if current and _size(current) + 2 + _size(paragraph) <= max_bytes:
            current = f"{current}\n\n{paragraph}"
            continue
        flush(PAUSE_PARAGRAPH_MS)
        if _size(paragraph) <= max_bytes:
            current = paragraph
            continue
        # a long paragraph: fill chunks with whole sentences
        for sentence in sentences(paragraph):
            for piece in [sentence] if _size(sentence) <= max_bytes else _split_long(sentence, max_bytes):
                candidate = f"{current} {piece}" if current else piece
                if _size(candidate) <= max_bytes:
                    current = candidate
                else:
                    flush(PAUSE_MID_MS)
                    current = piece
    flush(PAUSE_PARAGRAPH_MS)
    if chunks:
        chunks[-1]["pause_ms"] = 0
    return chunks


def normalize(raw: list) -> list[Chunk]:
    """Chunks stored before kinds existed were plain strings."""
    return [
        c if isinstance(c, dict) else {"text": c, "kind": "paragraph", "pause_ms": PAUSE_PARAGRAPH_MS}
        for c in raw
    ]
