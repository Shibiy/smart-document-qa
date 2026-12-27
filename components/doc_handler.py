"""Reads PDFs (including scanned ones), Word (.docx) files and page images.

Every file becomes the same kind of LangChain Document objects that
process_multiple_pdfs() already returns (metadata: doc_name, page), so the
chunking, embeddings, FAISS, re-ranking, chat, summary, compare and quiz code
needs no changes.

  * Normal PDFs : handled by the existing pdf_handler, exactly as before.
  * Scanned PDFs: pages with no text are read with OCR (Tesseract).
  * Word files  : paragraphs and tables are read with python-docx and grouped
                  into "pages" of about PAGE_CHARS characters.
  * Images      : .png / .jpg / .jpeg are read with OCR as a single page.
"""
import io
import os
from functools import lru_cache

from langchain_core.documents import Document

from components.pdf_handler import process_multiple_pdfs

MIN_TEXT_CHARS = 30      # a PDF page with less text than this is treated as scanned
OCR_DPI = 250            # resolution used when a PDF page is turned into an image
PAGE_CHARS = 3000        # size of one "page" of a Word file
PAGE_BASE = 1            # first page number; must match pdf_handler (the app's
                         # "page 5" questions compare against metadata["page"])
IMAGE_EXTS = {".png", ".jpg", ".jpeg"}


def _doc(text, name, page, **extra):
    return Document(page_content=text,
                    metadata={"doc_name": name, "page": page, "source": name, **extra})


# ----------------------------------------------------------------- OCR
@lru_cache(maxsize=1)
def _ocr_engine():
    try:
        import pytesseract
    except ImportError as e:
        raise RuntimeError("OCR needs extra packages: pip install pytesseract pillow pypdfium2") from e
    cmd = os.getenv("TESSERACT_CMD")
    if not cmd and os.name == "nt":
        for guess in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                      r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
            if os.path.exists(guess):
                cmd = guess
                break
    pytesseract.pytesseract.tesseract_cmd = cmd or "tesseract"
    try:
        pytesseract.get_tesseract_version()
    except Exception as e:
        raise RuntimeError(
            "The Tesseract OCR program was not found. Install it "
            "(Windows: https://github.com/UB-Mannheim/tesseract/wiki) or set "
            "TESSERACT_CMD in your .env file.") from e
    return pytesseract


def _ocr_image(image) -> str:
    engine = _ocr_engine()
    return engine.image_to_string(image.convert("RGB"),
                                  lang=os.getenv("OCR_LANG", "eng")).strip()


# ----------------------------------------------------------------- PDF
def _pdf_page_count(data: bytes) -> int:
    import pypdfium2 as pdfium
    return len(pdfium.PdfDocument(data))


def _ocr_pdf_pages(data: bytes, name: str, page_numbers, base: int):
    """OCR the given page numbers (numbered from `base`) of a PDF."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(data)
    out = []
    for number in page_numbers:
        bitmap = pdf[number - base].render(scale=OCR_DPI / 72)
        text = _ocr_image(bitmap.to_pil())
        if len(text) >= 1:
            out.append(_doc(text, name, number, ocr=True))
    return out


def _process_pdf(f):
    try:
        docs = list(process_multiple_pdfs([f]))
    except Exception:
        docs = []
    good = [d for d in docs if len(d.page_content.strip()) >= MIN_TEXT_CHARS]

    data = f.getvalue()
    try:
        count = _pdf_page_count(data)
    except Exception:
        return docs  # cannot count pages: keep whatever the normal reader found

    text_pages = {d.metadata.get("page") for d in good}
    base = 0 if 0 in text_pages else PAGE_BASE
    missing = [p for p in range(base, count + base) if p not in text_pages]
    if not missing:
        return docs

    try:
        scanned = _ocr_pdf_pages(data, f.name, missing, base)
    except RuntimeError:
        if good:
            return docs      # OCR unavailable, but the PDF still has real text pages
        raise
    if not scanned:
        return docs
    return sorted(good + scanned, key=lambda d: d.metadata.get("page", 0))


# ----------------------------------------------------------------- Word
def _word_blocks(word):
    """Paragraph texts and table rows in the order they appear in the file."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    for child in word.element.body.iterchildren():
        if child.tag.endswith("}p"):
            text = Paragraph(child, word).text.strip()
            if text:
                yield text
        elif child.tag.endswith("}tbl"):
            for row in Table(child, word).rows:
                cells = []
                for cell in row.cells:
                    t = cell.text.strip()
                    if t and (not cells or cells[-1] != t):  # merged cells repeat
                        cells.append(t)
                if cells:
                    yield " | ".join(cells)


def _process_docx(f):
    from docx import Document as WordDocument
    word = WordDocument(io.BytesIO(f.getvalue()))
    docs, buffer, page = [], "", PAGE_BASE
    for block in _word_blocks(word):
        buffer += block + "\n"
        if len(buffer) >= PAGE_CHARS:
            docs.append(_doc(buffer.strip(), f.name, page))
            buffer, page = "", page + 1
    if buffer.strip():
        docs.append(_doc(buffer.strip(), f.name, page))
    return docs


# ----------------------------------------------------------------- images
def _process_image(f):
    from PIL import Image
    text = _ocr_image(Image.open(io.BytesIO(f.getvalue())))
    return [_doc(text, f.name, PAGE_BASE, ocr=True)] if text else []


# ----------------------------------------------------------------- entry point
def process_documents(files):
    """Drop-in replacement for process_multiple_pdfs() that also accepts
    scanned PDFs, .docx files and images."""
    documents = []
    for f in files:
        ext = os.path.splitext(f.name)[1].lower()
        if ext == ".pdf":
            documents.extend(_process_pdf(f))
        elif ext == ".docx":
            documents.extend(_process_docx(f))
        elif ext in IMAGE_EXTS:
            documents.extend(_process_image(f))
    return documents
