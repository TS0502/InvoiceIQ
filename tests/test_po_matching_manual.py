
import hashlib
import uuid
from decimal import Decimal

from database.db import SessionLocal
from database.models import Invoice, InvoiceLine
from src.matching.po_matcher import match_invoice_to_po

TEST_TAX_RATE = Decimal("0.18")


def create_test_invoice(
    vendor="ABC Supplies",
    currency="INR",
    item_code="LAP001",
    quantity=Decimal(2),
    unit_price=Decimal(50000),
    status="PENDING",
):
    """Create a temporary invoice for matching and validation tests."""

    db = SessionLocal()

    try:
        subtotal = quantity * unit_price
        tax_amount = subtotal * TEST_TAX_RATE
        total_amount = subtotal + tax_amount

        invoice = Invoice(
            vendor_name=vendor,
            invoice_number=f"TEST-{uuid.uuid4().hex[:10]}",
            invoice_date="2026-12-29",
            po_number="PO1001",
            currency=currency,
            subtotal=subtotal,
            tax_amount=tax_amount,
            total_amount=total_amount,
            file_name="temporary_test_invoice.pdf",
            file_hash=hashlib.sha256(
                uuid.uuid4().bytes
            ).hexdigest(),
            status=status,
            decision_reason="Temporary matching test.",
        )

        db.add(invoice)
        db.flush()

        line = InvoiceLine(
            invoice_id=invoice.id,
            item_code=item_code,
            item_description="Temporary test item",
            quantity=quantity,
            unit_price=unit_price,
            line_total=subtotal,
        )

        db.add(line)
        db.commit()

        return invoice.id

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def delete_test_invoice(invoice_id):
    """Delete a temporary invoice and its dependent records."""

    db = SessionLocal()

    try:
        invoice = (
            db.query(Invoice)
            .filter(Invoice.id == invoice_id)
            .first()
        )

        if invoice:
            db.delete(invoice)
            db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def run_test(name, expected_status, **invoice_args):
    """Create, match and clean up one temporary invoice."""

    invoice_id = None

    try:
        invoice_id = create_test_invoice(**invoice_args)

        result = match_invoice_to_po(invoice_id)

        passed = result["match_status"] == expected_status

        print(
            f"{'PASS' if passed else 'FAIL'} | {name}"
        )

        print("Expected:", expected_status)
        print("Actual:", result["match_status"])

        if result["issues"]:
            for issue in result["issues"]:
                print(" -", issue)

        return passed

    finally:
        if invoice_id is not None:
            delete_test_invoice(invoice_id)


if __name__ == "__main__":

    print("\nPO MATCHING DISCREPANCY TESTS")
    print("============================\n")

    results = []

    # Test 1: Correct invoice
    results.append(
        run_test(
            "Correct invoice",
            "MATCHED",
        )
    )

    # Test 2: Incorrect unit price
    results.append(
        run_test(
            "Price mismatch",
            "ISSUES_FOUND",
            unit_price=Decimal(51000),
        )
    )

    # Test 3: Quantity exceeds original PO quantity
    results.append(
        run_test(
            "Quantity exceeds PO",
            "ISSUES_FOUND",
            quantity=Decimal(101),
        )
    )

    # Test 4: Unknown item code
    results.append(
        run_test(
            "Unknown item code",
            "ISSUES_FOUND",
            item_code="UNKNOWN001",
        )
    )

    # Test 5: Vendor mismatch
    results.append(
        run_test(
            "Vendor mismatch",
            "ISSUES_FOUND",
            vendor="Different Supplier",
        )
    )

    # Test 6: Currency mismatch
    results.append(
        run_test(
            "Currency mismatch",
            "ISSUES_FOUND",
            currency="USD",
        )
    )

    # Test 7: Previously approved invoice consumes capacity.
    previous_invoice_id = None

    try:
        previous_invoice_id = create_test_invoice(
            quantity=Decimal(99),
            status="APPROVED",
        )

        results.append(
            run_test(
                "Cumulative quantity exceeds PO",
                "ISSUES_FOUND",
                quantity=Decimal(2),
            )
        )

    finally:
        if previous_invoice_id is not None:
            delete_test_invoice(previous_invoice_id)

    print("\nFINAL TEST SUMMARY")
    print("==================")
    print(f"Passed: {sum(results)} / {len(results)}")
    print(f"Failed: {len(results) - sum(results)} / {len(results)}")

    if not all(results):
        raise SystemExit(1)

    print("\nALL MATCHING TESTS PASSED")
