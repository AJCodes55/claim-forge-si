"""SEC05/FR14 server-managed PDF upload and page-aware draft extraction.

shortcut: extraction supports only the documented layout below (course fixtures); other
layouts produce gaps the adjuster fills in at confirmation. Upgrade if real invoices are approved.

    LINE <id> | <description> | <quantity> | <unit> | <unit price> | <amount>
    SUBTOTAL <amount> / TAX RATE <percent>% / TAX <amount> / DISCOUNT <amount>
    DISCOUNT TIMING BEFORE_TAX|AFTER_TAX / TOTAL <amount>
"""

import hashlib
import os
import re
import sqlite3
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import BinaryIO

from pydantic import ValidationError
from pypdf import PdfReader

from adjudicator.contracts.schemas import ArtifactReference, DraftField, InvoiceDraft, InvoicePayload, PageDiagnostic, utcnow
from adjudicator.ingestion.errors import IntakeError, NotFound, UnsupportedDocument, UploadTooLarge
from adjudicator.storage.db import transaction
from adjudicator.ingestion.private_files import ensure_private_directory, open_private_file
from adjudicator.security.injection import MAX_TEXT, MAX_TOTAL, screen

EXTRACTOR_VERSION = "layout-v2-injection-screen"
LOW_TEXT_CHARS = 40
MAX_PAGES = 50
CHUNK = 64 * 1024
ARTIFACT_RE = re.compile(r"^art_[a-f0-9]{32}$")
CASE_RE = re.compile(r"^[A-Za-z0-9_\-]{3,64}$")
AMOUNT = r"\$?([\d,]+(?:\.\d+)?)"
LINE_RE = re.compile(rf"^LINE\s+(\S+)\s*\|\s*(.+?)\s*\|\s*([\d.]+)\s*\|\s*(\S*)\s*\|\s*{AMOUNT}\s*\|\s*{AMOUNT}$")
TOTAL_RES = {
    "stated_subtotal": re.compile(rf"^SUBTOTAL\s+{AMOUNT}$"),
    "tax_rate": re.compile(r"^TAX RATE\s+([\d.]+)\s*%$"),
    "stated_tax_amount": re.compile(rf"^TAX\s+{AMOUNT}$"),
    "discount_amount": re.compile(rf"^DISCOUNT\s+{AMOUNT}$"),
    "discount_timing": re.compile(r"^DISCOUNT TIMING\s+(BEFORE_TAX|AFTER_TAX)$"),
    "stated_total": re.compile(rf"^TOTAL\s+{AMOUNT}$"),
}


def artifact_path(upload_root: Path, artifact_id: str) -> Path:
    root = upload_root.resolve()
    if not ARTIFACT_RE.fullmatch(artifact_id):
        raise NotFound("artifact not found")
    path = root / f"{artifact_id}.pdf"
    if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
        raise NotFound("artifact not found")
    return path


def store_upload(conn: sqlite3.Connection, upload_root: Path, case_id: str, stream: BinaryIO, max_bytes: int) -> ArtifactReference:
    """Stream to a server-named private file, enforcing max_bytes before storing excess data."""
    if not CASE_RE.fullmatch(case_id):
        raise IntakeError("invalid case_id")
    ensure_private_directory(upload_root)
    artifact_id = f"art_{uuid.uuid4().hex}"
    part = upload_root.resolve() / f"{artifact_id}.part"
    digest, size = hashlib.sha256(), 0
    created = False
    try:
        fd = open_private_file(part)
        created = True
        with os.fdopen(fd, "wb") as out:
            while chunk := stream.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise UploadTooLarge(f"upload exceeds the {max_bytes}-byte limit")
                digest.update(chunk)
                out.write(chunk)
        page_count = _validate_pdf(part)
        os.replace(part, part.with_suffix(".pdf"))
    except BaseException:
        # Exclusive-create failure means this path is not ours. Do not unlink an
        # existing file or symlink planted at the candidate name during cleanup.
        if created:
            part.unlink(missing_ok=True)
        raise
    ref = ArtifactReference(artifact_id=artifact_id, case_id=case_id, sha256=digest.hexdigest(),
                            size_bytes=size, page_count=page_count, created_at=utcnow())
    with transaction(conn):
        conn.execute("INSERT INTO artifacts VALUES (?,?,?,?,?,?)",
                     (ref.artifact_id, ref.case_id, ref.sha256, ref.size_bytes, ref.page_count, ref.created_at.isoformat()))
    return ref


def _validate_pdf(path: Path) -> int:
    with open(path, "rb") as f:
        if f.read(5) != b"%PDF-":
            raise UnsupportedDocument("not a PDF (missing %PDF- signature)")
    try:
        reader = PdfReader(path)
        encrypted = reader.is_encrypted
        pages = 0 if encrypted else len(reader.pages)
    except Exception:
        raise UnsupportedDocument("PDF could not be parsed; enter the invoice manually") from None
    if encrypted:
        raise UnsupportedDocument("encrypted PDFs are not supported; enter the invoice manually")
    if not 1 <= pages <= MAX_PAGES:
        raise UnsupportedDocument(f"PDF must have 1 to {MAX_PAGES} pages (has {pages})")
    return pages


def _has_images(page) -> bool:
    xobjects = (page.get("/Resources") or {}).get("/XObject")
    if xobjects is None:
        return False
    return any(x.get_object().get("/Subtype") == "/Image" for x in xobjects.get_object().values())


def _num(text: str) -> str:
    return text.replace(",", "")


def extract_draft(upload_root: Path, artifact: ArtifactReference, draft_version: int) -> InvoiceDraft:
    reader = PdfReader(artifact_path(upload_root, artifact.artifact_id))
    pages, fields, gaps, warnings = [], [], [], []
    lines: list[dict] = []
    totals: dict[str, str] = {}
    security_signals = []
    page_context, context_chars = [], 0
    for n, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        # Screen the entire extracted page, including text ignored by the invoice
        # parser and white/hidden text when the extractor exposes it.
        security_signals.extend(s.replace("root", f"root.{n}", 1) for s in screen(text))
        context_chars += len(text) + 1
        if context_chars <= MAX_TOTAL:
            page_context.append(text)
        else:
            security_signals.append("injection-screen-v1:SCAN_FAILED:root")
        if len(security_signals) > 50:
            security_signals = security_signals[:49] + ["injection-screen-v1:SCAN_FAILED:root"]
        chars = len("".join(text.split()))
        images = _has_images(page)
        pages.append(PageDiagnostic(page_number=n, text_chars=chars, has_images=images, low_text=chars < LOW_TEXT_CHARS))
        if chars < LOW_TEXT_CHARS:
            warnings.append(f"page {n}: only {chars} text characters (low-text signal, not a scan verdict); check this page")
        if images:
            warnings.append(f"page {n}: contains images; text inside images is not extracted")
        if len(text) > MAX_TEXT:
            gaps.append(f"page {n}: extracted text exceeds the processing allowance; enter invoice manually")
            continue
        for raw in text.splitlines():
            line = raw.strip()
            if m := LINE_RE.match(line):
                lines.append({"line_id": m[1], "description": m[2], "quantity": m[3], "unit": m[4] or None,
                              "unit_price": _num(m[5]), "stated_amount": _num(m[6])})
                fields.append(DraftField(field=f"line:{m[1]}", page_number=n, line_text=line[:500]))
                continue
            for name, rx in TOTAL_RES.items():
                if m := rx.match(line):
                    if name in totals:
                        warnings.append(f"page {n}: duplicate {name} ignored")
                    elif name == "tax_rate":
                        try:
                            totals[name] = str(Decimal(m[1]) / 100)
                        except InvalidOperation:
                            break
                    else:
                        totals[name] = _num(m[1]) if name != "discount_timing" else m[1]
                    fields.append(DraftField(field=name, page_number=n, line_text=line[:500]))
                    break

    # Individually innocuous page fragments may form an instruction together.
    # Only aggregate/root signals are new; per-page signals already retain location.
    security_signals.extend(s for s in screen(page_context) if s.endswith(':root'))
    security_signals = list(dict.fromkeys(security_signals))[:50]
    invoice = {"currency": "USD", "line_items": lines, **totals}
    if not lines:
        gaps.append("no invoice line items found")
    if "stated_total" not in totals:
        gaps.append("invoice total not found")
    if not gaps:
        try:
            InvoicePayload.model_validate(invoice)
        except ValidationError as e:
            gaps.append(f"extracted values do not form a valid invoice ({e.error_count()} error(s))")
    return InvoiceDraft(case_id=artifact.case_id, artifact_id=artifact.artifact_id, draft_version=draft_version,
                        extractor_version=EXTRACTOR_VERSION, invoice=invoice, fields=fields, gaps=gaps,
                        warnings=warnings, pages=pages, security_signals=security_signals)
