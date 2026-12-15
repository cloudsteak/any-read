"""PDF to clean text. Text-based PDFs only; scanned pages need OCR, which the MVP does not do."""

from __future__ import annotations

import io
import re

from pypdf import PdfReader
from pypdf.errors import PyPdfError


class PdfError(ValueError):
    """The file cannot be turned into text. The message is safe to show to the user."""


_PAGE_NUMBER = re.compile(r"^\s*\d{1,4}\s*$", re.MULTILINE)
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")
_SENTENCE_END = re.compile(r"[.!?…:][\"')\]»”]*\s*$")


def extract_text(data: bytes, max_chars: int) -> str:
    if not data.startswith(b"%PDF-"):
        raise PdfError("A fájl nem PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise PdfError("A PDF jelszóval védett.")
        raw_pages = [page.extract_text() or "" for page in reader.pages]
        raw_pages = strip_running_lines(raw_pages)
        parts: list[str] = []
        total = 0
        for raw in raw_pages:
            text = _clean_page(raw)
            if text:
                parts.append(text)
                total += len(text)
            if total > max_chars:
                raise PdfError("A dokumentum túl hosszú.")
    except PdfError:
        raise
    except (PyPdfError, ValueError, KeyError, RecursionError) as exc:
        raise PdfError("A PDF nem olvasható.") from exc

    out = ""
    for part in parts:
        if not out:
            out = part
        elif _SENTENCE_END.search(out):
            out += "\n\n" + part
        else:
            out += " " + part  # a sentence that runs over a page break
    return out.strip()


_EDGE_LINES = 2  # how many lines at the top and bottom of a page can be a running header or footer
_MIN_PAGES = 4


def _line_key(line: str) -> str:
    # "Report 2024 - 12" and "Report 2024 - 13" are the same running line
    return re.sub(r"\d+", "#", " ".join(line.split())).lower()


def strip_running_lines(pages: list[str]) -> list[str]:
    """Remove headers and footers that repeat on most pages (title, chapter, "Page 3 of 10").

    Only the first and last few lines of a page are considered, and only lines that repeat on at least
    half of the pages, so a book without running headers (an ebook) comes out unchanged.
    """
    if len(pages) < _MIN_PAGES:
        return pages
    split = [[ln for ln in page.replace("\r", "").split("\n")] for page in pages]

    def edges(lines: list[str]) -> list[int]:
        filled = [i for i, ln in enumerate(lines) if ln.strip()]
        if len(filled) <= 2 * _EDGE_LINES:  # too short to tell a header from the body
            return []
        return filled[:_EDGE_LINES] + filled[-_EDGE_LINES:]

    counts: dict[str, int] = {}
    for lines in split:
        for key in {_line_key(lines[i]) for i in edges(lines)}:
            counts[key] = counts.get(key, 0) + 1
    needed = max(3, (len(pages) + 1) // 2)
    repeated = {k for k, n in counts.items() if n >= needed and re.search(r"[^\W\d_#]|#", k)}
    out = []
    for lines in split:
        drop = {i for i in set(edges(lines)) if _line_key(lines[i]) in repeated}
        out.append("\n".join(ln for i, ln in enumerate(lines) if i not in drop))
    return out


def _clean_page(text: str) -> str:
    text = text.replace("\r", "")
    text = _PAGE_NUMBER.sub("", text)
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    paragraphs = [re.sub(r"\s*\n\s*", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    return "\n\n".join(p for p in paragraphs if p)
