import pytest

from app.chunker import split_text
from app.pdf import PdfError, extract_text

from .conftest import make_pdf


def test_chunks_respect_the_byte_limit_and_keep_all_text():
    text = "Első mondat. Második, hosszabb mondat árvíztűrő tükörfúrógéppel! Harmadik?\n\nÚj bekezdés következik itt."
    for limit in (30, 60, 200):
        chunks = split_text(text, limit)
        assert all(len(c.encode()) <= limit for c in chunks)
        assert " ".join(chunks).replace("  ", " ") == " ".join(text.split())


def test_one_endless_word_is_still_split():
    chunks = split_text("a" * 100, 30)
    assert all(len(c.encode()) <= 30 for c in chunks)
    assert "".join(chunks) == "a" * 100


def test_multibyte_text_is_split_by_bytes_not_characters():
    chunks = split_text("ő" * 50, 20)  # two bytes each
    assert all(len(c.encode()) <= 20 for c in chunks)
    assert "".join(chunks) == "ő" * 50


def test_extract_text_reads_a_simple_pdf():
    assert extract_text(make_pdf("Hello world."), 1000) == "Hello world."


def test_extract_text_rejects_non_pdf_and_broken_pdf():
    with pytest.raises(PdfError):
        extract_text(b"plain text", 1000)
    with pytest.raises(PdfError):
        extract_text(b"%PDF-1.4 garbage", 1000)


def test_extract_text_enforces_the_size_cap():
    with pytest.raises(PdfError):
        extract_text(make_pdf("x" * 500), 100)
