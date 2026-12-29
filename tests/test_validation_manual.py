
from decimal import Decimal

from database.db import SessionLocal
from database.models import Invoice
from src.validation.rules import validate_invoice
from tests.test_po_matching_manual import (
    create_test_invoice,
    delete_test_invoice,
)


def modify_invoice(invoice_id, **changes):
    """Modify selected fields of a temporary invoice."""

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


def run_validation_test(name, expected, **kwargs):
    """Create, validate and clean up one temporary invoice."""

    invoice_id = None

    try:
        invoice_id = create_test_invoice(**kwargs)

        result = validate_invoice(invoice_id)

        actual = result["decision"]
        passed = actual == expected

        print(f"{'PASS' if passed else 'FAIL'} | {name}")
        print("Expected:", expected)
        print("Actual:", actual)

        for reason in result["reasons"]:
            print(" -", reason)

        return passed

    finally:
        if invoice_id is not None:
            delete_test_invoice(invoice_id)


if __name__ == "__main__":

    print("\nINVOICE VALIDATION TESTS")
    print("========================\n")

    results = []

    # Test 1: Correct invoice
    results.append(
        run_validation_test(
            "Valid invoice",
            "APPROVE",
        )
    )

    # Test 2: Price mismatch
    results.append(
        run_validation_test(
            "Price mismatch",
            "REVIEW",
            unit_price=Decimal(51000),
        )
    )

    # Test 3: Quantity exceeds PO
    results.append(
        run_validation_test(
            "Quantity exceeds PO",
            "REVIEW",
            quantity=Decimal(101),
        )
    )

    # Test 4: Vendor mismatch
    results.append(
        run_validation_test(
            "Vendor mismatch",
            "REJECT",
            vendor="Different Supplier",
        )
    )

    # Test 5: Currency mismatch
    results.append(
        run_validation_test(
            "Currency mismatch",
            "REJECT",
            currency="USD",
        )
    )

    # Test 6: Unknown item
    results.append(
        run_validation_test(
            "Unknown item code",
            "REVIEW",
            item_code="UNKNOWN001",
        )
    )

    # Test 7: Subtotal discrepancy
    invoice_id = None

    try:
        invoice_id = create_test_invoice()

        modify_invoice(
            invoice_id,
            subtotal=Decimal(99998),
        )

        result = validate_invoice(invoice_id)
        passed = result["decision"] == "REVIEW"

        results.append(passed)

        print(
            f"{'PASS' if passed else 'FAIL'} | "
            "Subtotal discrepancy"
        )
        print("Expected: REVIEW")
        print("Actual:", result["decision"])

        for reason in result["reasons"]:
            print(" -", reason)

    finally:
        if invoice_id is not None:
            delete_test_invoice(invoice_id)

    # Final summary
    print("\nFINAL TEST SUMMARY")
    print("==================")
    print(f"Passed: {sum(results)} / {len(results)}")
    print(f"Failed: {len(results) - sum(results)} / {len(results)}")

    if not all(results):
        raise SystemExit(1)

    print("\nALL VALIDATION TESTS PASSED")
