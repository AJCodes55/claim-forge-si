"""Builds minimal synthetic PDFs: each page has text lines and/or a 1x1 image."""

INVOICE_LINES = [
    "SYNTHETIC ROOFING CO - INVOICE",
    "LINE L1 | Remove and replace architectural shingles | 24 | square | $385.00 | $9,240.00",
    "LINE L2 | Ice and water shield | 6 | roll | $92.50 | $555.00",
    "LINE L3 | Tear-off labor | 16 | hour | $65.00 | $1,040.00",
    "SUBTOTAL $10,835.00",
    "TAX RATE 8.25%",
    "TAX $893.89",
    "TOTAL $11,728.89",
]


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages: list[tuple[list[str], bool]]) -> bytes:
    objs = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        4: b"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceGray /BitsPerComponent 8 /Length 1 >>\nstream\n\xff\nendstream",
    }
    kids = []
    for i, (lines, image) in enumerate(pages):
        page_id, content_id = 5 + 2 * i, 6 + 2 * i
        ops = []
        if lines:
            ops += ["BT /F1 10 Tf 12 TL 40 750 Td"] + [f"({_esc(line)}) Tj T*" for line in lines] + ["ET"]
        if image:
            ops.append("q 300 0 0 300 50 300 cm /Im1 Do Q")
        stream = "\n".join(ops).encode()
        objs[content_id] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
        xobj = " /XObject << /Im1 4 0 R >>" if image else ""
        objs[page_id] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content_id} 0 R "
                         f"/Resources << /Font << /F1 3 0 R >>{xobj} >> >>").encode()
        kids.append(f"{page_id} 0 R")
    objs[2] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()

    out, offsets = bytearray(b"%PDF-1.4\n"), {}
    for n in sorted(objs):
        offsets[n] = len(out)
        out += b"%d 0 obj\n" % n + objs[n] + b"\nendobj\n"
    xref, size = len(out), max(objs) + 1
    out += b"xref\n0 %d\n0000000000 65535 f \n" % size
    for n in range(1, size):
        out += b"%010d 00000 n \n" % offsets[n]
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref)
    return bytes(out)
