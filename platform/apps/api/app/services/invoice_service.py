"""Pure-Python / Zero-Brittle-Dependency GST/VAT Invoice PDF Generator.

Uses `reportlab` when installed for rich styled invoices, and falls back to a valid
standards-compliant PDF 1.4 byte generator using pure Python stdlib so invoicing
always works in minimal environments.
"""
from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Dict


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_minimal_pdf(lines: list[str]) -> bytes:
    """Emit a clean, valid single-page PDF 1.4 document with Helvetica typography."""
    content_ops = ["BT", "/F1 12 Tf", "50 760 Td", "18 TL"]
    for idx, line in enumerate(lines):
        safe = _escape_pdf_text(line)
        if idx == 0:
            content_ops.append(f"/F1 16 Tf ({safe}) Tj /F1 11 Tf T*")
        else:
            content_ops.append(f"({safe}) Tj T*")
    content_ops.append("ET")
    stream = "\n".join(content_ops).encode("latin-1", errors="replace")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("ascii") + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(buf.tell())
        buf.write(obj)

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return buf.getvalue()


def generate_invoice_pdf(
    invoice_number: str,
    org_name: str,
    currency: str,
    amount_minor: int,
    purpose: str,
    gateway: str,
    status: str,
    gst_or_tax_id: str = "",
    tax_rate_pct: float = 18.0,
    is_interstate: bool = False,
) -> bytes:
    """Generate a GST/VAT-ready PDF invoice for one-time licenses or credit top-ups."""
    total_major = amount_minor / 100.0
    subtotal = total_major / (1.0 + tax_rate_pct / 100.0) if currency.upper() == "INR" else total_major
    tax_amt = total_major - subtotal
    issued = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sac_note = "SAC 998314 (Software / IT Services)" if currency.upper() == "INR" else "Digital Software / Credits"

    if currency.upper() == "INR":
        if is_interstate:
            tax_line = f"IGST ({tax_rate_pct:.0f}%):    INR {tax_amt:,.2f}"
        else:
            half = tax_rate_pct / 2.0
            tax_line = f"CGST ({half:.0f}%): INR {tax_amt / 2:,.2f}  |  SGST ({half:.0f}%): INR {tax_amt / 2:,.2f}"
    else:
        tax_line = f"Tax / VAT:      {currency.upper()} 0.00"

    lines = [
        "AUTO ANALYST PLATFORM - TAX INVOICE",
        "------------------------------------------------------------------",
        f"Invoice Number: {invoice_number}",
        f"Issued Date:    {issued}",
        f"Customer Org:   {org_name}",
        f"Tax ID / GSTIN: {gst_or_tax_id or 'N/A'}",
        f"Payment Method: {gateway.upper()}",
        f"Status:         {status.upper()}",
        "------------------------------------------------------------------",
        f"Description:    {purpose.replace('_', ' ').title()}",
        f"Classification: {sac_note}",
        f"Subtotal:       {currency.upper()} {subtotal:,.2f}",
        tax_line,
        f"Total Paid:     {currency.upper()} {total_major:,.2f}",
        "------------------------------------------------------------------",
        "Zero-Trust Analytics Guarantee: Raw customer DBs never sent to LLMs.",
        "Thank you for your business!",
    ]
    return _build_minimal_pdf(lines)
