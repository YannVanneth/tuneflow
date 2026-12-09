"""Build small test documents in code (no binary fixtures in the repo)."""

import io
import zipfile

from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject


def pdf_bytes(pages: list[str], *, password: str | None = None) -> bytes:
    """A PDF whose pages hold the given text (one line each; empty string = a page with no text)."""
    writer = PdfWriter()
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    font_ref = writer._add_object(font)
    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        stream = DecodedStreamObject()
        if text:
            safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            stream.set_data(f"BT /F1 10 Tf 40 700 Td ({safe}) Tj ET".encode("latin-1"))
        page[NameObject("/Contents")] = writer._add_object(stream)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref}),
            NameObject("/ProcSet"): ArrayObject([NameObject("/PDF"), NameObject("/Text")]),
        })
    if password:
        writer.encrypt(user_password=password, algorithm="AES-128")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def docx_bytes() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading("Returns", level=1)
    doc.add_paragraph("You can return any item within 30 days of delivery.")
    doc.add_heading("Refunds", level=2)
    doc.add_paragraph("Refunds reach your card within 5 to 7 working days.")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def xlsx_bytes() -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Prices"
    ws.append(["Product", "Price"])
    ws.append(["Tea", 2.5])
    ws.append(["Coffee", 3])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def zip_bomb_docx(uncompressed_bytes: int) -> bytes:
    """A .docx-shaped zip with one member that expands to `uncompressed_bytes` of zeros."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        with z.open("word/document.xml", "w", force_zip64=True) as f:
            block = b"\0" * (1024 * 1024)
            left = uncompressed_bytes
            while left > 0:
                f.write(block[: min(left, len(block))])
                left -= len(block)
    return out.getvalue()


HTML = """<!doctype html><html><head><title>Shop help</title></head><body>
<nav>Home | Shop | Cart</nav>
<article><h1>Delivery times</h1>
<p>Orders inside Phnom Penh arrive the next working day. We pack every order by hand in our own shop.</p>
<p>Orders to other provinces take two to four working days, depending on the road and the weather.</p>
<h2>Tracking</h2>
<p>Every parcel has a tracking number that we send by text message as soon as the parcel leaves the shop.</p>
</article><footer>Copyright Shop</footer></body></html>"""
