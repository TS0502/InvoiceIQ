
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from database.db import SessionLocal
from database.models import AuditLog, Invoice, InvoiceLine
from src.extraction.text_extractor import InvoiceData


class InvoicePersistenceError(Exception):
    """Raised when an invoice cannot be saved to the database."""


class InvoiceAlreadyExistsError(InvoicePersistenceError):
    """Raised when an invoice already exists in the database."""


def save_invoice(
    invoice_data: InvoiceData,
    file_metadata: dict[str, Any],
) -> int:
    """
    Persist an extracted invoice and its line items.

    Duplicate checks:
    1. SHA-256 file hash.
    2. Case-insensitive vendor name and invoice number.

    Creates an audit log within the same transaction.

    Returns:
        Database ID of the newly created invoice.
    """

    # 1. Validate invoice header
    if not invoice_data.vendor_name:
        raise InvoicePersistenceError(
            "Vendor name is missing."
        )

    if not invoice_data.invoice_number:
        raise InvoicePersistenceError(
            "Invoice number is missing."
        )

    vendor_name = invoice_data.vendor_name.strip()
    invoice_number = invoice_data.invoice_number.strip()

    if not vendor_name or not invoice_number:
        raise InvoicePersistenceError(
            "Vendor name and invoice number cannot be blank."
        )

    if len(vendor_name) > 200:
        raise InvoicePersistenceError(
            "Vendor name exceeds 200 characters."
        )

    if len(invoice_number) > 100:
        raise InvoicePersistenceError(
            "Invoice number exceeds 100 characters."
        )

    # 2. Validate file metadata
    file_hash = file_metadata.get("file_hash")
    file_name = file_metadata.get("file_name")

    if not file_hash or not file_name:
        raise InvoicePersistenceError(
            "File metadata is incomplete."
        )

    if len(file_hash) != 64:
        raise InvoicePersistenceError(
            "Invalid SHA-256 file hash."
        )

    # 3. Validate invoice line items
    if not invoice_data.line_items:
        raise InvoicePersistenceError(
            "No invoice line items were extracted."
        )

    invoice_lines = []

    for index, line in enumerate(
        invoice_data.line_items,
        start=1,
    ):

        if line.quantity is None or line.quantity <= 0:
            raise InvoicePersistenceError(
                f"Line {index}: invalid quantity."
            )

        if line.unit_price is None or line.unit_price < 0:
            raise InvoicePersistenceError(
                f"Line {index}: invalid unit price."
            )

        if line.line_total is None or line.line_total < 0:
            raise InvoicePersistenceError(
                f"Line {index}: invalid line total."
            )

        if not line.description:
            raise InvoicePersistenceError(
                f"Line {index}: missing description."
            )

        if len(line.description) > 300:
            raise InvoicePersistenceError(
                f"Line {index}: description exceeds 300 characters."
            )

        invoice_lines.append(
            InvoiceLine(
                item_code=line.item_code,
                item_description=line.description,
                quantity=line.quantity,
                unit_price=line.unit_price,
                line_total=line.line_total,
                tax_rate=line.tax_rate,
            )
        )

    # 4. Prepare invoice date
    invoice_date = (
        invoice_data.invoice_date.isoformat()
        if invoice_data.invoice_date
        else None
    )

    # 5. Open database session
    db = SessionLocal()

    try:

        # 6. Check duplicate file hash
        existing_hash = (
            db.query(Invoice)
            .filter(Invoice.file_hash == file_hash)
            .first()
        )

        if existing_hash:
            raise InvoiceAlreadyExistsError(
                "This exact invoice file already exists in the database."
            )

        # 7. Check duplicate vendor and invoice number
        existing_invoice = (
            db.query(Invoice)
            .filter(
                func.lower(Invoice.vendor_name) == vendor_name.lower(),
                func.lower(Invoice.invoice_number)
                == invoice_number.lower(),
            )
            .first()
        )

        if existing_invoice:
            raise InvoiceAlreadyExistsError(
                f"Invoice {invoice_number} from {vendor_name} "
                "already exists in the database."
            )

        # 8. Create invoice header
        invoice = Invoice(
            vendor_name=vendor_name,
            invoice_number=invoice_number,
            invoice_date=invoice_date,
            po_number=invoice_data.po_number,
            currency=invoice_data.currency or "INR",
            subtotal=invoice_data.subtotal,
            tax_amount=invoice_data.tax_amount,
            total_amount=invoice_data.total_amount,
            file_name=file_name,
            file_hash=file_hash,
            status="PENDING",
            decision_reason=(
                "Awaiting purchase order matching and validation."
            ),
            lines=invoice_lines,
        )

        db.add(invoice)
        db.flush()

        # 9. Create audit log
        audit_log = AuditLog(
            invoice_id=invoice.id,
            action="INVOICE_INGESTED",
            decision="PENDING",
            reason=(
                f"Invoice {invoice_number} successfully extracted "
                f"from {file_name}. Awaiting PO validation."
            ),
        )

        db.add(audit_log)

        # 10. Commit everything together
        db.commit()

        return invoice.id

    except IntegrityError as error:

        db.rollback()

        raise InvoicePersistenceError(
            "Database integrity error. "
            "The invoice may already exist."
        ) from error

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# =========================================================
# STANDALONE EXECUTION / TESTING
# =========================================================

if __name__ == "__main__":

    from src.extraction.text_extractor import extract_invoice_text
    from src.ingestion.invoice_reader import (
        DuplicateInvoiceError,
        read_invoice,
    )

    sample_path = "data/sample_invoices/sample_invoice_001.pdf"

    try:

        print("READING INVOICE PDF...")

        metadata = read_invoice(sample_path)

        print("EXTRACTING STRUCTURED DATA...")

        extracted_data = extract_invoice_text(
            metadata["extracted_text"]
        )

        print("SAVING INVOICE TO DATABASE...")

        invoice_id = save_invoice(
            invoice_data=extracted_data,
            file_metadata=metadata,
        )

        print("\nINVOICE SAVED SUCCESSFULLY")
        print("Database invoice ID:", invoice_id)
        print("Vendor:", extracted_data.vendor_name)
        print("Invoice number:", extracted_data.invoice_number)
        print("Line items:", len(extracted_data.line_items))
        print("Initial status: PENDING")

    except DuplicateInvoiceError as error:

        print("\nDUPLICATE INVOICE:", error)

    except InvoiceAlreadyExistsError as error:

        print("\nDUPLICATE INVOICE:", error)

    except InvoicePersistenceError as error:

        print("\nPERSISTENCE FAILED:", error)

    except Exception as error:

        print("\nPROCESSING FAILED:", error)
        raise
