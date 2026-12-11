"""
Real text extraction + chunking (Phase 2.4). No embeddings here — that's Phase 2.4b
(docs/backend/09-implementation-roadmap.md). Every function here does real parsing of real
file bytes; nothing is a stub or a fabricated placeholder.
"""

from dataclasses import dataclass

from docx import Document as DocxDocument
from pypdf import PdfReader
from pypdf.errors import PdfReadError

CHUNK_SIZE_CHARS = 1000
CHUNK_OVERLAP_CHARS = 150


class ParseError(Exception):
    """Raised for a file that cannot be parsed at all (corrupt, encrypted without a password,
    unsupported structure). Caller marks the document 'failed' with this message."""


class NeedsOcrError(Exception):
    """Raised when the file parses but yields no extractable text layer (e.g. a scanned PDF with
    no OCR text). Caller marks the document 'needs_ocr' rather than silently producing empty
    chunks — per the product rule against claiming scanned-document support without real OCR."""


@dataclass
class ExtractedPage:
    page_number: int | None  # None for formats with no page concept (docx, txt)
    text: str


def extract_pages(file_bytes: bytes, file_type: str) -> list[ExtractedPage]:
    if file_type == "pdf":
        return _extract_pdf(file_bytes)
    if file_type == "docx":
        return _extract_docx(file_bytes)
    if file_type == "txt":
        return _extract_txt(file_bytes)
    raise ParseError(f"Unsupported file type for extraction: {file_type}")


def _extract_pdf(file_bytes: bytes) -> list[ExtractedPage]:
    import io

    try:
        reader = PdfReader(io.BytesIO(file_bytes))
    except PdfReadError as exc:
        raise ParseError(f"Could not read PDF structure: {exc}") from exc

    if reader.is_encrypted:
        try:
            # Try an empty password — some PDFs are "encrypted" with no real password (owner-only
            # restrictions). A real password-protected PDF still fails here and is reported as such.
            reader.decrypt("")
        except Exception as exc:
            raise ParseError(f"PDF is password-protected and could not be opened: {exc}") from exc

    pages: list[ExtractedPage] = []
    any_text = False
    for i, page in enumerate(reader.pages):
        try:
            text = page.extract_text() or ""
        except Exception as exc:  # noqa: BLE001 — a single malformed page must not abort the whole file
            text = ""
        if text.strip():
            any_text = True
        pages.append(ExtractedPage(page_number=i + 1, text=text))

    if not any_text:
        raise NeedsOcrError("No extractable text layer found in any page (likely a scanned PDF)")
    return pages


def _extract_docx(file_bytes: bytes) -> list[ExtractedPage]:
    import io

    try:
        doc = DocxDocument(io.BytesIO(file_bytes))
    except Exception as exc:
        raise ParseError(f"Could not read DOCX structure: {exc}") from exc

    text = "\n".join(p.text for p in doc.paragraphs)
    if not text.strip():
        raise NeedsOcrError("DOCX contains no extractable text (empty or image-only document)")
    return [ExtractedPage(page_number=None, text=text)]


def _extract_txt(file_bytes: bytes) -> list[ExtractedPage]:
    try:
        text = file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = file_bytes.decode("latin-1")
        except Exception as exc:
            raise ParseError(f"Could not decode text file: {exc}") from exc
    if not text.strip():
        raise ParseError("Text file is empty")
    return [ExtractedPage(page_number=None, text=text)]


@dataclass
class Chunk:
    chunk_index: int
    page_number: int | None
    text: str
    char_start: int
    char_end: int


def chunk_pages(
    pages: list[ExtractedPage],
    chunk_size: int = CHUNK_SIZE_CHARS,
    overlap: int = CHUNK_OVERLAP_CHARS,
) -> list[Chunk]:
    """Chunks each page's text independently (a chunk never spans two pages, so page-number
    citations stay accurate), with a char-based sliding window and overlap."""
    chunks: list[Chunk] = []
    index = 0
    for page in pages:
        text = page.text
        if not text.strip():
            continue
        start = 0
        length = len(text)
        while start < length:
            end = min(start + chunk_size, length)
            chunk_text = text[start:end]
            if chunk_text.strip():
                chunks.append(
                    Chunk(chunk_index=index, page_number=page.page_number, text=chunk_text, char_start=start, char_end=end)
                )
                index += 1
            if end >= length:
                break
            start = end - overlap
    return chunks
