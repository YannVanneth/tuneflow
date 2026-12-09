import pytest

from tests.fixtures.ingest.make import HTML, docx_bytes, pdf_bytes, xlsx_bytes, zip_bomb_docx
from tuneflow_api.ingest import extract as extract_mod
from tuneflow_api.ingest.extract import IngestError, extract_text

LINE = "Our shop opens at nine in the morning and closes at six in the evening on weekdays."


def write(tmp_path, name: str, data: bytes | str):
    p = tmp_path / name
    p.write_bytes(data.encode() if isinstance(data, str) else data)
    return p


def test_pdf_docx_xlsx_csv_md_html_extract(tmp_path):
    pdf = extract_text(write(tmp_path, "a.pdf", pdf_bytes([LINE, LINE.upper()])), "handbook.pdf")
    assert pdf.n_pages == 2
    assert "nine in the morning" in pdf.text and "NINE IN THE MORNING" in pdf.text

    doc = extract_text(write(tmp_path, "b.docx", docx_bytes()), "returns.docx")
    assert doc.n_pages is None
    assert [h for h, _ in doc.sections] == ["Returns", "Refunds"]
    assert "30 days" in doc.sections[0][1] and "5 to 7" in doc.sections[1][1]

    xls = extract_text(write(tmp_path, "c.xlsx", xlsx_bytes()), "prices.xlsx")
    assert xls.sections[0][0] == "Prices"
    assert "Product: Tea; Price: 2.5" in xls.text and "Product: Coffee; Price: 3" in xls.text

    csv = extract_text(write(tmp_path, "d.csv", "Name,Hours\nMain shop,9-6\nMarket stall,7-12\n"), "shops.csv")
    assert "Name: Main shop; Hours: 9-6" in csv.text and "Name: Market stall; Hours: 7-12" in csv.text

    md = extract_text(write(tmp_path, "e.md", "intro line\n# Hours\nOpen at 9.\n## Holidays\nClosed on 1 Jan.\n"), "faq.md")
    assert md.sections == [(None, "intro line"), ("Hours", "Open at 9."), ("Holidays", "Closed on 1 Jan.")]

    txt = extract_text(write(tmp_path, "f.txt", "សួស្តី ពិភពលោក\nplain text"), "notes.txt")
    assert "សួស្តី" in txt.text

    html = extract_text(write(tmp_path, "g.html", HTML), "help.html")
    assert "next working day" in html.text and "tracking number" in html.text
    assert "Copyright Shop" not in html.text  # boilerplate dropped


def test_scanned_or_empty_pdf_is_a_plain_error(tmp_path):
    with pytest.raises(IngestError) as e:
        extract_text(write(tmp_path, "s.pdf", pdf_bytes(["", "", "p3"])), "scan.pdf")
    assert e.value.code == "scanned_pdf"


def test_password_protected_pdf_and_office_files(tmp_path):
    with pytest.raises(IngestError) as e:
        extract_text(write(tmp_path, "p.pdf", pdf_bytes([LINE], password="secret")), "locked.pdf")
    assert e.value.code == "password_protected"
    # Office files saved with a password are OLE containers, not zips.
    ole = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 512
    with pytest.raises(IngestError) as e:
        extract_text(write(tmp_path, "p.docx", ole), "locked.docx")
    assert e.value.code == "password_protected"


def test_docx_zip_bomb_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(extract_mod, "MAX_UNCOMPRESSED_BYTES", 2 * 1024 * 1024)
    with pytest.raises(IngestError) as e:
        extract_text(write(tmp_path, "bomb.docx", zip_bomb_docx(3 * 1024 * 1024)), "bomb.docx")
    assert e.value.code == "file_too_big"


def test_unsupported_broken_and_empty_files(tmp_path):
    with pytest.raises(IngestError) as e:
        extract_text(write(tmp_path, "x.exe", b"MZ"), "tool.exe")
    assert e.value.code == "unsupported_file"
    with pytest.raises(IngestError) as e:
        extract_text(write(tmp_path, "x.pdf", b"not a pdf at all"), "broken.pdf")
    assert e.value.code == "no_text_found"
    with pytest.raises(IngestError) as e:
        extract_text(write(tmp_path, "x.txt", "  \n\n "), "empty.txt")
    assert e.value.code == "no_text_found"
    with pytest.raises(IngestError) as e:
        extract_text(write(tmp_path, "x.docx", b"PK not really a zip"), "broken.docx")
    assert e.value.code == "no_text_found"


def _with_xml_part(data: bytes, member: str, xml: bytes) -> bytes:
    import io
    import zipfile

    src, out = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for info in src.infolist():
            z.writestr(info, xml if info.filename == member else src.read(info))
    return out.getvalue()


def test_office_xml_with_entities_is_refused(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP-SECRET")
    xxe = (f'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY s SYSTEM "file://{secret}">]>'
           '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheets>'
           '<sheet name="&s;" sheetId="1" r:id="rId1" xmlns:r="http://schemas.openxmlformats.org/'
           'officeDocument/2006/relationships"/></sheets></workbook>').encode()
    bad = _with_xml_part(xlsx_bytes(), "xl/workbook.xml", xxe)
    with pytest.raises(IngestError) as e:
        extract_text(write(tmp_path, "x.xlsx", bad), "x.xlsx")
    assert e.value.code == "unsupported_file"
    utf16 = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE x []><x/>'.encode("utf-16")
    with pytest.raises(IngestError) as e:
        extract_text(write(tmp_path, "y.docx", _with_xml_part(docx_bytes(), "word/document.xml", utf16)), "y.docx")
    assert e.value.code == "unsupported_file"
