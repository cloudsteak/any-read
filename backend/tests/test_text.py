import pytest

from app.chunker import normalize, split_document
from app.pdf import PdfError, extract_text

from .conftest import make_pdf


def _texts(chunks):
    return [c["text"] for c in chunks]


def test_chunks_respect_the_byte_limit_and_keep_all_text():
    text = "Első mondat. Második, hosszabb mondat árvíztűrő tükörfúrógéppel! Harmadik?\n\nÚj bekezdés következik itt."
    for limit in (30, 60, 200):
        chunks = split_document(text, limit)
        assert all(len(c.encode()) <= limit for c in _texts(chunks))
        assert " ".join(" ".join(_texts(chunks)).split()) == " ".join(text.split())


def test_one_endless_word_is_still_split():
    chunks = _texts(split_document("a" * 100, 30))
    assert all(len(c.encode()) <= 30 for c in chunks)
    assert "".join(chunks) == "a" * 100


def test_multibyte_text_is_split_by_bytes_not_characters():
    chunks = _texts(split_document("ő" * 50, 20))  # two bytes each
    assert all(len(c.encode()) <= 20 for c in chunks)
    assert "".join(chunks) == "ő" * 50


def test_paragraphs_stay_separate_inside_a_chunk():
    chunks = split_document("Első bekezdés vége.\n\nMásodik bekezdés vége.", 1200)
    assert _texts(chunks) == ["Első bekezdés vége.\n\nMásodik bekezdés vége."]


def test_a_heading_is_its_own_chunk_with_a_longer_pause():
    chunks = split_document("Bevezetés\n\nEz egy rendes mondat, amely véget ér.", 1200)
    assert [c["kind"] for c in chunks] == ["heading", "paragraph"]
    assert chunks[0]["pause_ms"] > 500
    assert chunks[-1]["pause_ms"] == 0


def test_no_sentence_split_after_an_abbreviation():
    text = "Sok dolog van, pl. ez és az. " + "Hosszú mondat következik itt. " * 6
    chunks = _texts(split_document(text, 60))
    assert not any(c.rstrip().endswith("pl.") for c in chunks)


def test_old_string_chunks_are_still_readable():
    assert normalize(["régi"]) == [{"text": "régi", "kind": "paragraph", "pause_ms": 550}]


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


WORDS = ["alma", "körte", "szilva", "barack", "dió", "cseresznye", "meggy", "eper", "málna", "szőlő"]


def _body(i: int, n: int = 5) -> str:
    return "\n".join(f"{WORDS[(i + k) % 10]} {WORDS[(i * 3 + k) % 10]} mondat {i * 10 + k}" for k in range(n))


def test_running_headers_and_footers_are_removed_but_body_text_stays():
    from app.pdf import strip_running_lines

    pages = [f"Éves jelentés 2024\n{_body(i)}\nOldal {i} / 8\nBizalmas" for i in range(1, 9)]
    out = "\n".join(strip_running_lines(pages))
    assert "Éves jelentés" not in out and "Oldal" not in out and "Bizalmas" not in out
    assert _body(5) in out


def test_a_book_without_running_lines_is_unchanged():
    from app.pdf import strip_running_lines

    pages = [_body(i, 7) for i in range(8)]
    assert strip_running_lines(pages) == pages


def test_short_documents_are_left_alone():
    from app.pdf import strip_running_lines

    pages = ["Fejléc\nszöveg a", "Fejléc\nszöveg b"]
    assert strip_running_lines(pages) == pages
