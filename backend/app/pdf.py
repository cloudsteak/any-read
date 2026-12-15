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
        parts: list[str] = []
        total = 0
        for page in reader.pages:
            text = _clean_page(page.extract_text() or "")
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


def _clean_page(text: str) -> str:
    text = text.replace("\r", "")
    text = _PAGE_NUMBER.sub("", text)
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    paragraphs = [re.sub(r"\s*\n\s*", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    return "\n\n".join(p for p in paragraphs if p)
