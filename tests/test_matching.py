
from decimal import Decimal

from src.matching.po_matcher import match_invoice_to_po
from tests.test_po_matching_manual import (
    create_test_invoice,
    delete_test_invoice,
)


def run_matching_test(**kwargs):
    invoice_id = create_test_invoice(**kwargs)

    try:
        return match_invoice_to_po(invoice_id)
    finally:
        delete_test_invoice(invoice_id)


def test_correct_invoice_matches():
    result = run_matching_test()

    assert result["match_status"] == "MATCHED"
    assert result["matched"] is True
    assert len(result["issues"]) == 0


def test_price_mismatch_is_detected():
    result = run_matching_test(
        unit_price=Decimal(51000)
    )

    assert result["match_status"] == "ISSUES_FOUND"
    assert any("Price mismatch" in issue for issue in result["issues"])


def test_quantity_exceeding_po_is_detected():
    result = run_matching_test(
        quantity=Decimal(101)
    )

    assert result["match_status"] == "ISSUES_FOUND"
    assert any("Quantity exceeded" in issue for issue in result["issues"])


def test_unknown_item_is_detected():
    result = run_matching_test(
        item_code="UNKNOWN001"
    )

    assert result["match_status"] == "ISSUES_FOUND"
    assert any("not present" in issue for issue in result["issues"])


def test_vendor_mismatch_is_detected():
    result = run_matching_test(
        vendor="Different Supplier"
    )

    assert result["match_status"] == "ISSUES_FOUND"
    assert any("Vendor mismatch" in issue for issue in result["issues"])


def test_currency_mismatch_is_detected():
    result = run_matching_test(
        currency="USD"
    )

    assert result["match_status"] == "ISSUES_FOUND"
    assert any("Currency mismatch" in issue for issue in result["issues"])


def test_previously_approved_invoice_consumes_po_capacity():
    previous_invoice_id = create_test_invoice(
        quantity=Decimal(99),
        status="APPROVED",
    )

    try:
        result = run_matching_test(
            quantity=Decimal(2)
        )

        assert result["match_status"] == "ISSUES_FOUND"
        assert any(
            "Quantity exceeded" in issue
            for issue in result["issues"]
        )

    finally:
        delete_test_invoice(previous_invoice_id)
