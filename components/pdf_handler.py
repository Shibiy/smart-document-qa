import pdfplumber
from langchain_core.documents import Document


def process_multiple_pdfs(uploaded_files):
    """Read each uploaded PDF directly (no temp files, so it works on Windows).

    Returns one LangChain Document per page, with the file name and page
    number saved in the metadata so answers can cite their sources.
    """
    documents = []

    for uploaded_file in uploaded_files:
        uploaded_file.seek(0)
        with pdfplumber.open(uploaded_file) as pdf:
            for page_number, page in enumerate(pdf.pages, start=1):
                parts = []

                text = page.extract_text() or ""
                if text.strip():
                    parts.append(text.strip())

                # Keep table contents too, one row per line
                for table in page.extract_tables():
                    for row in table:
                        cells = [str(c).strip() for c in row if c]
                        if cells:
                            parts.append(" | ".join(cells))

                content = "\n".join(parts).strip()
                if content:
                    documents.append(Document(
                        page_content=content,
                        metadata={"doc_name": uploaded_file.name, "page": page_number},
                    ))

    return documents
