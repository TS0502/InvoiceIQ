
import hashlib
from pathlib import Path

import pymupdf

from database.db import SessionLocal
from database.models import Invoice

MAX_FILE_SIZE_MB = 15
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
MAX_PAGES = 100


class InvoiceReadError(Exception):
    """Raised when an invoice PDF cannot be processed."""


class DuplicateInvoiceError(InvoiceReadError):
    """Raised when an identical invoice file was already uploaded."""


def calculate_file_hash(file_path: Path) -> str:
    """Calculate the SHA-256 hash of a file."""

    sha256 = hashlib.sha256()

    with file_path.open("rb") as file:
        for chunk in iter(lambda: file.read(8192), b""):
            sha256.update(chunk)

    return sha256.hexdigest()


def check_duplicate(file_hash: str) -> bool:
    """Check whether the file hash already exists in the database."""

    db = SessionLocal()

    try:
        existing_invoice = (
            db.query(Invoice)
            .filter_by(file_hash=file_hash)
            .first()
        )

        return existing_invoice is not None

    finally:
        db.close()


def extract_pdf_text(file_path: Path) -> tuple[str, int]:
    """Extract text from every page of a PDF using PyMuPDF."""

    try:
        with pymupdf.open(file_path) as document:

            if document.is_encrypted:
                raise InvoiceReadError(
                    "Password-protected PDFs are not supported."
                )

            if len(document) == 0:
                raise InvoiceReadError("The PDF contains no pages.")

            if len(document) > MAX_PAGES:
                raise InvoiceReadError(
                    f"The PDF exceeds the {MAX_PAGES}-page limit."
                )

            extracted_pages = []

            for page in document:
                extracted_pages.append(page.get_text("text"))

            full_text = "\n".join(extracted_pages).strip()

            if not full_text:
                raise InvoiceReadError(
                    "No readable text was found. "
                    "This may be a scanned PDF. OCR is not supported yet."
                )

            return full_text, len(document)

    except InvoiceReadError:
        raise

    except Exception as error:
        raise InvoiceReadError(
            f"Unable to read PDF: {error}"
        ) from error


def read_invoice(pdf_path) -> dict:
    """
    Validate an invoice PDF, calculate its hash,
    check for duplicates and extract its text.

    Returns structured metadata and extracted PDF text.
    """

    file_path = Path(pdf_path)

    if not file_path.exists():
        raise InvoiceReadError(
            f"Invoice file does not exist: {file_path}"
        )

    if not file_path.is_file():
        raise InvoiceReadError("The supplied path is not a file.")

    if file_path.suffix.lower() != ".pdf":
        raise InvoiceReadError("Only PDF invoices are supported.")

    file_size = file_path.stat().st_size

    if file_size == 0:
        raise InvoiceReadError("The uploaded PDF is empty.")

    if file_size > MAX_FILE_SIZE_BYTES:
        raise InvoiceReadError(
            f"PDF exceeds the {MAX_FILE_SIZE_MB} MB file-size limit."
        )

    file_hash = calculate_file_hash(file_path)

    if check_duplicate(file_hash):
        raise DuplicateInvoiceError(
            "This exact invoice file has already been uploaded."
        )

    extracted_text, page_count = extract_pdf_text(file_path)

    return {
        "file_name": file_path.name,
        "file_path": str(file_path.resolve()),
        "file_size": file_size,
        "file_hash": file_hash,
        "page_count": page_count,
        "extracted_text": extracted_text,
    }


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print(
            "Usage: python -m src.ingestion.invoice_reader "
            "<path_to_invoice.pdf>"
        )
        raise SystemExit(1)

    try:
        result = read_invoice(sys.argv[1])

        print("INVOICE PDF READ SUCCESSFULLY")
        print("File:", result["file_name"])
        print("Pages:", result["page_count"])
        print("Size:", result["file_size"], "bytes")
        print("SHA-256:", result["file_hash"])
        print("\nEXTRACTED TEXT:")
        print(result["extracted_text"])

    except InvoiceReadError as error:
        print("INVOICE PROCESSING FAILED:", error)
        raise SystemExit(1)
