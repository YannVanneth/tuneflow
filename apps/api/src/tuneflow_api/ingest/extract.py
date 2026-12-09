"""Read the text out of people's files. Blocking work: callers run it in a worker thread.

Every failure is an IngestError whose code is a key of builds.errors.BUILD_ERRORS, so the person sees
a plain sentence and the other files of the build carry on."""

import csv
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from tuneflow_api.builds.schemas import ALLOWED_EXTENSIONS

MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024  # .docx and .xlsx are zips: refuse zip bombs before opening
MIN_PDF_CHARS_PER_PAGE = 20  # less than this on average = scanned pictures of pages
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # Office files saved with a password (and old .doc/.xls)
_MD_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")


class IngestError(Exception):
    def __init__(self, code: str, detail: str | None = None, *, n_pages: int | None = None):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail  # technical, for logs and admins
        self.n_pages = n_pages


@dataclass(frozen=True)
class Extracted:
    text: str
    n_pages: int | None
    sections: list[tuple[str | None, str]]  # (heading, text), in reading order


def _done(sections: list[tuple[str | None, str]], n_pages: int | None = None) -> Extracted:
    sections = [(h, t.strip()) for h, t in sections if t.strip()]
    if not sections:
        raise IngestError("no_text_found")
    text = "\n\n".join(f"{h}\n{t}" if h else t for h, t in sections)
    return Extracted(text=text, n_pages=n_pages, sections=sections)


def _read_text(path: Path) -> str:
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _markdown_sections(text: str) -> list[tuple[str | None, str]]:
    sections: list[tuple[str | None, str]] = []
    heading: str | None = None
    lines: list[str] = []
    for line in text.splitlines():
        m = _MD_HEADING.match(line)
        if m:
            sections.append((heading, "\n".join(lines)))
            heading, lines = m.group(1) or None, []
        else:
            lines.append(line)
    sections.append((heading, "\n".join(lines)))
    return sections


def _pdf(path: Path) -> Extracted:
    from pypdf import PdfReader
    from pypdf.errors import FileNotDecryptedError, PdfReadError

    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted and not reader.decrypt(""):  # an owner-only password still opens
            raise IngestError("password_protected")
        pages = [(page.extract_text() or "") for page in reader.pages]
    except IngestError:
        raise
    except FileNotDecryptedError:
        raise IngestError("password_protected") from None
    except (PdfReadError, ValueError, KeyError, TypeError, AttributeError, IndexError, NotImplementedError) as exc:
        raise IngestError("no_text_found", f"pdf: {type(exc).__name__}") from None
    n = len(pages)
    if n == 0:
        raise IngestError("no_text_found")
    if sum(len(p.strip()) for p in pages) / n < MIN_PDF_CHARS_PER_PAGE:
        raise IngestError("scanned_pdf", f"{n} pages", n_pages=n)
    return _done([(None, "\n\n".join(p.strip() for p in pages if p.strip()))], n_pages=n)


def _check_office_xml(z: zipfile.ZipFile, info: zipfile.ZipInfo) -> None:
    """Office never writes a DTD. One in a part means entity tricks (reading local files into the text, or
    billion-laughs expansion), and some reader libraries resolve entities, so the file is refused.
    Only UTF-8 parts are accepted, so a DTD can't hide in another encoding."""
    tail = b""
    with z.open(info) as fh:
        first = True
        while part := fh.read(1024 * 1024):
            if first:
                head = part.removeprefix(b"\xef\xbb\xbf").lstrip(b" \t\r\n")
                if (head and not head.startswith(b"<")) or b"\0" in part[:4]:
                    raise IngestError("unsupported_file", f"{info.filename} is not UTF-8 XML")
                first = False
            window = tail + part
            if b"<!DOCTYPE" in window or b"<!ENTITY" in window:
                raise IngestError("unsupported_file", f"{info.filename} declares a DTD")
            tail = window[-16:]


def _check_zip(path: Path) -> None:
    with path.open("rb") as fh:
        if fh.read(8) == OLE_MAGIC:
            raise IngestError("password_protected")
    try:
        with zipfile.ZipFile(path) as z:
            # zipfile never inflates a member past its declared size, so the declared sizes are a real bound.
            if sum(info.file_size for info in z.infolist()) > MAX_UNCOMPRESSED_BYTES:
                raise IngestError("file_too_big", "uncompressed size over the limit")
            for info in z.infolist():
                if info.filename.lower().endswith((".xml", ".rels")):
                    _check_office_xml(z, info)
    except zipfile.BadZipFile:
        raise IngestError("no_text_found", "not a zip") from None


def _docx(path: Path) -> Extracted:
    from docx import Document

    _check_zip(path)
    try:
        doc = Document(str(path))
    except Exception as exc:  # noqa: BLE001 - python-docx raises many kinds for broken files
        raise IngestError("no_text_found", f"docx: {type(exc).__name__}") from None
    sections: list[tuple[str | None, str]] = []
    heading: str | None = None
    lines: list[str] = []
    for para in doc.paragraphs:
        style = (para.style.name if para.style is not None else "") or ""
        text = para.text.strip()
        if style.startswith(("Heading", "Title")) and text:
            sections.append((heading, "\n".join(lines)))
            heading, lines = text, []
        elif text:
            lines.append(text)
    sections.append((heading, "\n".join(lines)))
    for table in doc.tables:
        sections.append((None, "\n".join(_rows_to_lines([[c.text for c in row.cells] for row in table.rows]))))
    return _done(sections)


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _rows_to_lines(rows) -> list[str]:
    """First non-empty row is the header; each later row becomes "Header: value; Header: value"."""
    header: list[str] | None = None
    out: list[str] = []
    for row in rows:
        cells = [_cell(v) for v in row]
        if not any(cells):
            continue
        if header is None:
            header = cells
            continue
        pairs = []
        for i, value in enumerate(cells):
            if not value:
                continue
            name = header[i] if i < len(header) and header[i] else f"Column {i + 1}"
            pairs.append(f"{name}: {value}")
        out.append("; ".join(pairs))
    if header is not None and not out:  # a single row: keep it as plain text
        out.append("; ".join(c for c in header if c))
    return out


def _xlsx(path: Path) -> Extracted:
    from openpyxl import load_workbook

    _check_zip(path)
    try:
        wb = load_workbook(str(path), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - openpyxl raises many kinds for broken files
        raise IngestError("no_text_found", f"xlsx: {type(exc).__name__}") from None
    try:
        sections = [(ws.title, "\n".join(_rows_to_lines(ws.iter_rows(values_only=True)))) for ws in wb.worksheets]
    finally:
        wb.close()
    return _done(sections)


def _csv(path: Path, filename: str) -> Extracted:
    text = _read_text(path)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = csv.reader(io.StringIO(text), dialect)
    return _done([(Path(filename).stem or None, "\n".join(_rows_to_lines(rows)))])


def html_sections(html: str) -> list[tuple[str | None, str]]:
    import trafilatura

    text = trafilatura.extract(html, output_format="markdown", include_comments=False, include_tables=True,
                               favor_recall=True)
    return _markdown_sections(text or "")


def extract_text(path: Path, filename: str) -> Extracted:
    path = Path(path)
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise IngestError("unsupported_file")
    if ext == ".pdf":
        return _pdf(path)
    if ext == ".docx":
        return _docx(path)
    if ext == ".xlsx":
        return _xlsx(path)
    if ext == ".csv":
        return _csv(path, filename)
    if ext in (".html", ".htm"):
        return _done(html_sections(_read_text(path)))
    return _done(_markdown_sections(_read_text(path)))  # .md and .txt
