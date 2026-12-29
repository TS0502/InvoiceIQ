
from decimal import Decimal

from database.db import SessionLocal
from database.models import Invoice
from src.validation.rules import validate_invoice
from tests.test_po_matching_manual import (
    create_test_invoice,
    delete_test_invoice,
)


def modify_invoice(invoice_id, **changes):
    db = SessionLocal()

    try:
        invoice = (
            db.query(Invoice)
            .filter(Invoice.id == invoice_id)
            .first()
        )

        for field, value in changes.items():
            setattr(invoice, field, value)

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def run_validation_test(**kwargs):
    invoice_id = create_test_invoice(**kwargs)

    try:
        return validate_invoice(invoice_id)
    finally:
        delete_test_invoice(invoice_id)


def test_valid_invoice_is_approved():
    result = run_validation_test()

    assert result["decision"] == "APPROVE"
    assert result["matching_status"] == "MATCHED"


def test_price_mismatch_requires_review():
    result = run_validation_test(
        unit_price=Decimal(51000)
    )

    assert result["decision"] == "REVIEW"


def test_quantity_exceeding_po_requires_review():
    result = run_validation_test(
        quantity=Decimal(101)
    )

    assert result["decision"] == "REVIEW"


def test_vendor_mismatch_is_rejected():
    result = run_validation_test(
        vendor="Different Supplier"
    )

    assert result["decision"] == "REJECT"


def test_currency_mismatch_is_rejected():
    result = run_validation_test(
        currency="USD"
    )

    assert result["decision"] == "REJECT"


def test_unknown_item_requires_review():
    result = run_validation_test(
        item_code="UNKNOWN001"
    )

    assert result["decision"] == "REVIEW"


def test_subtotal_discrepancy_requires_review():
    invoice_id = create_test_invoice()

    try:
        modify_invoice(
            invoice_id,
            subtotal=Decimal(99998),
        )

        result = validate_invoice(invoice_id)

        assert result["decision"] == "REVIEW"
        assert any(
            "Subtotal discrepancy" in reason
            for reason in result["reasons"]
        )

    finally:
        delete_test_invoice(invoice_id)


def test_missing_purchase_order_is_rejected():
    invoice_id = create_test_invoice()

    try:
        modify_invoice(
            invoice_id,
            po_number="PO9999",
        )

        result = validate_invoice(invoice_id)

        assert result["decision"] == "REJECT"

    finally:
        delete_test_invoice(invoice_id)
