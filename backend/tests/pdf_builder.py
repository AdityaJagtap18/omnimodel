"""
Builds a minimal, real, valid single-page PDF with an actual text content stream — not a mock.
Used so tests exercise the real pypdf extraction path against real PDF bytes, not a fixture that
merely claims to be a PDF.
"""


def build_simple_pdf(text: str = "Hello World from DocuTune") -> bytes:
    objects: list[bytes] = []

    objects.append(b"<</Type/Catalog/Pages 2 0 R>>")
    objects.append(b"<</Type/Pages/Kids[3 0 R]/Count 1>>")
    objects.append(
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 300]"
        b"/Resources<</Font<</F1 4 0 R>>>>/Contents 5 0 R>>"
    )
    objects.append(b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")

    stream_body = f"BT /F1 18 Tf 20 150 Td ({text}) Tj ET".encode("latin-1")
    objects.append(b"<</Length %d>>\nstream\n" % len(stream_body) + stream_body + b"\nendstream")

    out = bytearray()
    out += b"%PDF-1.4\n"
    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj".encode() + obj + b"endobj\n"

    xref_offset = len(out)
    n = len(objects) + 1
    out += f"xref\n0 {n}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer<</Size {n}/Root 1 0 R>>\n".encode()
    out += f"startxref\n{xref_offset}\n%%EOF".encode()
    return bytes(out)


def build_blank_pdf() -> bytes:
    """A real, valid single-page PDF with no text content stream at all — used to test the
    needs_ocr path (a page that genuinely has no extractable text)."""
    objects: list[bytes] = []
    objects.append(b"<</Type/Catalog/Pages 2 0 R>>")
    objects.append(b"<</Type/Pages/Kids[3 0 R]/Count 1>>")
    objects.append(b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 300]>>")

    out = bytearray()
    out += b"%PDF-1.4\n"
    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj".encode() + obj + b"endobj\n"

    xref_offset = len(out)
    n = len(objects) + 1
    out += f"xref\n0 {n}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer<</Size {n}/Root 1 0 R>>\n".encode()
    out += f"startxref\n{xref_offset}\n%%EOF".encode()
    return bytes(out)
