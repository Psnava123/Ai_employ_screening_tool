from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Any

# Production safety limits
MAX_FILE_SIZE_MB = 15
MAX_PDF_PAGES = 50
MIN_TEXT_LENGTH_FOR_OCR_CHECK = 30
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


# ==========================================
# HELPER: BUILD CONSISTENT RESPONSE DICT
# ==========================================
def _result(
    success: bool,
    text: str = "",
    error: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Always returns the exact same shape. 'text' is ALWAYS a string (never None)."""
    return {
        "success": success,
        "text": text or "",
        "error": error,
        "metadata": metadata or {},
    }


# ==========================================
# HELPER: CLEAN EXTRACTED TEXT FOR AI & POSTGRES
# ==========================================
def clean_extracted_text(raw_text: str) -> str:
    """Fixes common PDF/DOCX mess without breaking real formatting."""
    if not raw_text:
        return ""

    # 1. Remove null bytes (PostgreSQL crashes if you save '\x00')
    text = raw_text.replace("\x00", "")

    # 2. Replace non-breaking spaces and normalize line endings
    text = text.replace("\xa0", " ").replace("\r\n", "\n").replace("\r", "\n")

    # 3. Fix broken PDF line-wrap words like "Technol-\nogy" -> "Technology"
    text = re.sub(r"([a-z])-\n([a-z])", r"\1\2", text)

    # 4. Trim extra spaces on each line and collapse 3+ blank lines into 2
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


# ==========================================
# HELPER: READ BYTES & DETECT FILE TYPE
# ==========================================
def _read_input_bytes(
    file_input: Any,
    filename: str | None = None,
    max_size_mb: int = MAX_FILE_SIZE_MB,
) -> tuple[bytes | None, str, str | None]:
    """
    Accepts:
    - Local file path (str or Path)
    - Streamlit UploadedFile
    - FastAPI UploadFile
    - BytesIO / open binary file
    - Raw bytes
    """
    max_bytes = max_size_mb * 1024 * 1024

    if file_input is None:
        return None, "", "No file was provided."

    # Case 1: Local file path (str or Path)
    if isinstance(file_input, (str, Path)):
        path = Path(file_input)
        if not path.exists() or not path.is_file():
            return None, path.name, f"File not found: {path}"
        if path.stat().st_size > max_bytes:
            return None, path.name, f"File is too large. Max allowed size is {max_size_mb} MB."
        return path.read_bytes(), filename or path.name, None

    # Case 2: Raw bytes
    if isinstance(file_input, (bytes, bytearray)):
        data = bytes(file_input)
        if len(data) > max_bytes:
            return None, filename or "", f"File is too large. Max allowed size is {max_size_mb} MB."
        return data, filename or "", None

    # Case 3: FastAPI UploadFile (has .file and .filename)
    if hasattr(file_input, "file") and hasattr(file_input, "filename"):
        detected_name = filename or getattr(file_input, "filename", "") or ""
        stream = file_input.file
        try:
            stream.seek(0)
        except Exception:
            pass
        data = stream.read(max_bytes + 1)
        try:
            stream.seek(0)
        except Exception:
            pass
        if len(data) > max_bytes:
            return None, detected_name, f"File is too large. Max allowed size is {max_size_mb} MB."
        return data, detected_name, None

    # Case 4: Streamlit UploadedFile or BytesIO / binary stream
    detected_name = (
        filename
        or getattr(file_input, "name", "")
        or getattr(file_input, "filename", "")
        or ""
    )
    if hasattr(file_input, "getvalue"):
        data = file_input.getvalue()
        if len(data) > max_bytes:
            return None, detected_name, f"File is too large. Max allowed size is {max_size_mb} MB."
        return data, detected_name, None

    if hasattr(file_input, "read"):
        try:
            file_input.seek(0)
        except Exception:
            pass
        data = file_input.read(max_bytes + 1)
        try:
            file_input.seek(0)
        except Exception:
            pass
        if isinstance(data, str):
            data = data.encode("utf-8")
        if len(data) > max_bytes:
            return None, detected_name, f"File is too large. Max allowed size is {max_size_mb} MB."
        return data, detected_name, None

    return None, "", "Unsupported input object. Pass a file path, bytes, or uploaded file."


def _detect_extension(file_bytes: bytes, file_name: str) -> str:
    """Checks file name first, then checks real file signature (magic bytes)."""
    ext = Path(file_name).suffix.lower() if file_name else ""

    # Catch old Word .doc format cleanly
    if ext == ".doc" or file_bytes.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return ".doc"

    # Real PDF signature
    if file_bytes.lstrip().startswith(b"%PDF"):
        return ".pdf"

    # Real DOCX signature (DOCX is a ZIP containing word/document.xml)
    if file_bytes.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                if "word/document.xml" in zf.namelist():
                    return ".docx"
        except Exception:
            pass

    if ext in SUPPORTED_EXTENSIONS:
        return ext

    return ext


# ==========================================
# PDF EXTRACTION (3 LAYERS: PyMuPDF -> pypdf -> Optional OCR)
# ==========================================
def _extract_pdf_with_pymupdf(file_bytes: bytes, max_pages: int) -> tuple[str, int, str | None]:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return "", 0, "PYMUPDF_NOT_INSTALLED"

    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        if doc.is_encrypted:
            # Try empty password (unlocks read-only PDFs that have no user password)
            if not doc.authenticate(""):
                return "", 0, "PASSWORD_PROTECTED"

        page_count = len(doc)
        if page_count == 0:
            return "", 0, "PDF has 0 pages."
        if page_count > max_pages:
            return "", page_count, f"PDF has {page_count} pages. Max allowed is {max_pages} pages."

        pages_text: list[str] = []
        for page in doc:
            try:
                # sort=True keeps multi-column resumes in natural reading order
                page_txt = page.get_text("text", sort=True) or ""
            except TypeError:
                page_txt = page.get_text("text") or ""
            if page_txt.strip():
                pages_text.append(page_txt)

        return "\n\n".join(pages_text), page_count, None


def _extract_pdf_with_pypdf(file_bytes: bytes, max_pages: int) -> tuple[str, int, str | None]:
    try:
        from pypdf import PdfReader
    except ImportError:
        return "", 0, "PYPDF_NOT_INSTALLED"

    reader = PdfReader(io.BytesIO(file_bytes))
    if reader.is_encrypted:
        try:
            status = reader.decrypt("")
            if not status:
                return "", 0, "PASSWORD_PROTECTED"
        except Exception:
            return "", 0, "PASSWORD_PROTECTED"

    page_count = len(reader.pages)
    if page_count == 0:
        return "", 0, "PDF has 0 pages."
    if page_count > max_pages:
        return "", page_count, f"PDF has {page_count} pages. Max allowed is {max_pages} pages."

    pages_text: list[str] = []
    for page in reader.pages:
        page_txt = page.extract_text() or ""
        if page_txt.strip():
            pages_text.append(page_txt)

    return "\n\n".join(pages_text), page_count, None


def _extract_pdf_with_ocr(file_bytes: bytes, max_pages: int) -> tuple[str, str | None]:
    """Optional fallback for scanned image PDFs (only runs if pytesseract + Pillow + PyMuPDF are installed)."""
    try:
        import fitz
        import pytesseract
        from PIL import Image
    except ImportError:
        return "", "OCR_NOT_AVAILABLE"

    try:
        ocr_pages: list[str] = []
        with fitz.open(stream=file_bytes, filetype="pdf") as doc:
            for page in doc[:max_pages]:
                pix = page.get_pixmap(dpi=200)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                txt = pytesseract.image_to_string(img) or ""
                if txt.strip():
                    ocr_pages.append(txt)
        return "\n\n".join(ocr_pages), None
    except Exception as exc:
        return "", str(exc)


def _extract_pdf(file_bytes: bytes, max_pages: int) -> dict[str, Any]:
    warnings: list[str] = []
    page_count = 0

    # Layer 1: PyMuPDF (Primary)
    text, pages, err = "", 0, None
    try:
        text, pages, err = _extract_pdf_with_pymupdf(file_bytes, max_pages)
        page_count = max(page_count, pages)
    except Exception as exc:
        err = str(exc)

    if err == "PASSWORD_PROTECTED":
        return _result(False, error="This PDF is password-protected. Please upload an unlocked PDF.")
    if err and "Max allowed is" in err:
        return _result(False, error=err)

    cleaned = clean_extracted_text(text)
    if len(cleaned) >= MIN_TEXT_LENGTH_FOR_OCR_CHECK:
        return _result(
            True,
            text=cleaned,
            metadata={"extractor_used": "pymupdf", "page_count": page_count, "warnings": warnings},
        )

    if err and err != "PYMUPDF_NOT_INSTALLED":
        warnings.append(f"PyMuPDF fallback triggered: {err}")

    # Layer 2: pypdf (Backup)
    try:
        pypdf_text, pages2, err2 = _extract_pdf_with_pypdf(file_bytes, max_pages)
        page_count = max(page_count, pages2)
        if err2 == "PASSWORD_PROTECTED":
            return _result(False, error="This PDF is password-protected. Please upload an unlocked PDF.")
        if err2 and "Max allowed is" in err2:
            return _result(False, error=err2)

        cleaned2 = clean_extracted_text(pypdf_text)
        if len(cleaned2) > len(cleaned):
            cleaned = cleaned2
            if len(cleaned) >= MIN_TEXT_LENGTH_FOR_OCR_CHECK:
                return _result(
                    True,
                    text=cleaned,
                    metadata={"extractor_used": "pypdf", "page_count": page_count, "warnings": warnings},
                )
    except Exception as exc:
        warnings.append(f"pypdf backup failed: {exc}")

    # Layer 3: Optional OCR for scanned image PDFs
    ocr_text, ocr_err = _extract_pdf_with_ocr(file_bytes, max_pages)
    cleaned_ocr = clean_extracted_text(ocr_text)
    if len(cleaned_ocr) > len(cleaned):
        return _result(
            True,
            text=cleaned_ocr,
            metadata={"extractor_used": "pymupdf+ocr", "page_count": page_count, "warnings": warnings},
        )

    # If we at least got some short text (like a 2-line test PDF), return it
    if cleaned:
        return _result(
            True,
            text=cleaned,
            metadata={"extractor_used": "partial_pdf", "page_count": page_count, "warnings": warnings},
        )

    if ocr_err == "OCR_NOT_AVAILABLE":
        return _result(
            False,
            error="No readable text found in this PDF. It looks like a scanned image PDF (OCR is not installed).",
            metadata={"page_count": page_count, "warnings": warnings},
        )

    return _result(
        False,
        error="Could not extract readable text from this PDF. It may be empty, scanned, or corrupted.",
        metadata={"page_count": page_count, "warnings": warnings},
    )


# ==========================================
# DOCX EXTRACTION (HEADERS + BODY + TABLES + TEXT BOXES + FOOTERS)
# ==========================================
def _extract_table_lines(table) -> list[str]:
    """Reads all table cells (including nested tables) without repeating merged cells."""
    lines: list[str] = []
    seen_tc_ids: set[int] = set()

    for row in table.rows:
        row_cells: list[str] = []
        for cell in row.cells:
            tc_id = id(cell._tc)
            if tc_id in seen_tc_ids:
                continue
            seen_tc_ids.add(tc_id)

            cell_parts: list[str] = []
            for para in cell.paragraphs:
                if para.text.strip():
                    cell_parts.append(para.text.strip())
            for nested_table in cell.tables:
                cell_parts.extend(_extract_table_lines(nested_table))

            cell_text = " ".join(cell_parts).strip()
            if cell_text:
                row_cells.append(cell_text)

        if row_cells:
            lines.append(" | ".join(row_cells))

    return lines


def _extract_textbox_lines(root_element) -> list[str]:
    """Reads text hidden inside Word text boxes / sidebar shapes."""
    lines: list[str] = []
    for elem in root_element.iter():
        if elem.tag.endswith("}txbxContent"):
            for child in elem.iter():
                if child.tag.endswith("}p"):
                    runs = [
                        node.text
                        for node in child.iter()
                        if node.tag.endswith("}t") and node.text
                    ]
                    line = "".join(runs).strip()
                    if line:
                        lines.append(line)
    return lines


def _extract_docx(file_bytes: bytes) -> dict[str, Any]:
    try:
        import docx
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError:
        return _result(False, error="python-docx is not installed. Run: uv add python-docx")

    try:
        doc = docx.Document(io.BytesIO(file_bytes))
    except zipfile.BadZipFile:
        return _result(False, error="This DOCX file is corrupted or not a valid Word (.docx) document.")
    except Exception as exc:
        return _result(False, error=f"Could not open DOCX file: {exc}")

    parts: list[str] = []
    seen_headers_footers: set[str] = set()

    # 1. Headers (often hold candidate Name, Email, Phone)
    for section in doc.sections:
        for hdr in (section.first_page_header, section.header):
            if hdr is None:
                continue
            hdr_lines = [p.text.strip() for p in hdr.paragraphs if p.text.strip()]
            for tbl in hdr.tables:
                hdr_lines.extend(_extract_table_lines(tbl))
            hdr_block = "\n".join(hdr_lines).strip()
            if hdr_block and hdr_block not in seen_headers_footers:
                seen_headers_footers.add(hdr_block)
                parts.append(hdr_block)

    # 2. Main Body (Paragraphs AND Tables in exact top-to-bottom order)
    for child in doc.element.body:
        if child.tag.endswith("}p"):
            para_text = Paragraph(child, doc).text.strip()
            if para_text:
                parts.append(para_text)
        elif child.tag.endswith("}tbl"):
            tbl_lines = _extract_table_lines(Table(child, doc))
            if tbl_lines:
                parts.append("\n".join(tbl_lines))

    # 3. Text boxes / Shapes (fancy Canva/Word templates put Skills/Contact here)
    existing_text = "\n".join(parts)
    textbox_lines = [
        line for line in _extract_textbox_lines(doc.element.body)
        if line not in existing_text
    ]
    if textbox_lines:
        parts.append("\n".join(textbox_lines))

    # 4. Footers
    for section in doc.sections:
        for ftr in (section.first_page_footer, section.footer):
            if ftr is None:
                continue
            ftr_lines = [p.text.strip() for p in ftr.paragraphs if p.text.strip()]
            for tbl in ftr.tables:
                ftr_lines.extend(_extract_table_lines(tbl))
            ftr_block = "\n".join(ftr_lines).strip()
            if ftr_block and ftr_block not in seen_headers_footers:
                seen_headers_footers.add(ftr_block)
                parts.append(ftr_block)

    cleaned = clean_extracted_text("\n\n".join(parts))
    if not cleaned:
        return _result(False, error="No readable text found inside this DOCX file.")

    return _result(
        True,
        text=cleaned,
        metadata={"extractor_used": "python-docx-full"},
    )


# ==========================================
# TXT EXTRACTION (ENCODING-SAFE)
# ==========================================
def _extract_txt(file_bytes: bytes) -> dict[str, Any]:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            decoded = file_bytes.decode(encoding)
            cleaned = clean_extracted_text(decoded)
            if not cleaned:
                return _result(False, error="This text file is empty.")
            return _result(
                True,
                text=cleaned,
                metadata={"extractor_used": f"txt-{encoding}"},
            )
        except UnicodeDecodeError:
            continue

    return _result(False, error="Could not decode this text file.")


# ==========================================
# MAIN PUBLIC FUNCTION
# ==========================================
def extract_text_from_file(
    uploaded_file: Any,
    filename: str | None = None,
    max_size_mb: int = MAX_FILE_SIZE_MB,
    max_pdf_pages: int = MAX_PDF_PAGES,
) -> dict[str, Any]:
    """
    Production file loader for PDF, DOCX, and TXT files.
    Accepts: Streamlit UploadedFile, FastAPI UploadFile, file path (str/Path), BytesIO, or raw bytes.

    Always returns:
    {
        "success": bool,
        "text": str,        # Always a string (empty "" on failure)
        "error": str | None,
        "metadata": dict
    }
    """
    try:
        file_bytes, detected_name, read_error = _read_input_bytes(
            uploaded_file, filename=filename, max_size_mb=max_size_mb
        )
        if read_error:
            return _result(False, error=read_error)

        if not file_bytes:
            return _result(False, error="The uploaded file is empty (0 bytes).")

        ext = _detect_extension(file_bytes, detected_name)

        if ext == ".doc":
            return _result(
                False,
                error="Old Word (.doc) format is not supported. Please save it as .docx or .pdf and upload again.",
            )

        if ext == ".pdf":
            res = _extract_pdf(file_bytes, max_pages=max_pdf_pages)
        elif ext == ".docx":
            res = _extract_docx(file_bytes)
        elif ext == ".txt":
            res = _extract_txt(file_bytes)
        else:
            return _result(
                False,
                error="Unsupported file type. Please upload a PDF, DOCX, or TXT file.",
            )

        res["metadata"].update(
            {
                "file_name": detected_name,
                "file_type": ext,
                "char_count": len(res["text"]),
            }
        )
        return res

    except Exception as exc:
        return _result(False, error=f"Unexpected file reading error: {exc}")