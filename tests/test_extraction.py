
from datetime import date
from decimal import Decimal

from src.extraction.text_extractor import extract_invoice_text


SAMPLE_INVOICE = """
ABC SUPPLIES
Vendor: ABC Supplies
Invoice Number: INV-2026-001
Invoice Date: 15-12-2026
PO Number: PO1001
Currency: INR

ITEM CODE  DESCRIPTION       QTY    UNIT PRICE    TOTAL
LAP001     Laptop            2      50000.00      100000.00
MOU001     Wireless Mouse    5      500.00        2500.00

Subtotal: 102500.00
GST: 18450.00
Grand Total: 120950.00
"""


def test_extract_vendor_name():
    result = extract_invoice_text(SAMPLE_INVOICE)
    assert result.vendor_name == "ABC Supplies"


def test_extract_invoice_number():
    result = extract_invoice_text(SAMPLE_INVOICE)
    assert result.invoice_number == "INV-2026-001"


def test_extract_invoice_date():
    result = extract_invoice_text(SAMPLE_INVOICE)
    assert result.invoice_date == date(2026, 12, 15)


def test_extract_po_number():
    result = extract_invoice_text(SAMPLE_INVOICE)
    assert result.po_number == "PO1001"


def test_extract_currency():
    result = extract_invoice_text(SAMPLE_INVOICE)
    assert result.currency == "INR"


def test_extract_financial_totals():
    result = extract_invoice_text(SAMPLE_INVOICE)

    assert result.subtotal == Decimal("102500.00")
    assert result.tax_amount == Decimal("18450.00")
    assert result.total_amount == Decimal("120950.00")


def test_extract_line_items():
    result = extract_invoice_text(SAMPLE_INVOICE)

    assert len(result.line_items) == 2

    assert result.line_items[0].item_code == "LAP001"
    assert result.line_items[0].quantity == Decimal(2)
    assert result.line_items[0].unit_price == Decimal("50000.00")

    assert result.line_items[1].item_code == "MOU001"
    assert result.line_items[1].description == "Wireless Mouse"
    assert result.line_items[1].quantity == Decimal(5)
