"""Split text into pieces a speech request can take, at paragraph and sentence boundaries."""

from __future__ import annotations

import re

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+")


def _size(text: str) -> int:
    return len(text.encode("utf-8"))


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


def split_text(text: str, max_bytes: int) -> list[str]:
    chunks: list[str] = []
    current = ""
    for paragraph in (p.strip() for p in text.split("\n\n")):
        if not paragraph:
            continue
        for sentence in _SENTENCE_SPLIT.split(paragraph):
            for piece in ([sentence] if _size(sentence) <= max_bytes else _split_long(sentence, max_bytes)):
                candidate = f"{current} {piece}".strip() if current else piece
                if _size(candidate) <= max_bytes:
                    current = candidate
                else:
                    chunks.append(current)
                    current = piece
    if current:
        chunks.append(current)
    return chunks
