
from pathlib import Path

import pymupdf

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "data" / "sample_invoices"
OUTPUT_FILE = OUTPUT_DIR / "sample_invoice_001.pdf"


def create_sample_invoice():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    invoice_text = [
        "ABC SUPPLIES",
        "Vendor: ABC Supplies",
        "Invoice Number: INV-2026-001",
        "Invoice Date: 15-12-2026",
        "PO Number: PO1001",
        "Currency: INR",
        "",
        "ITEM CODE  DESCRIPTION       QTY    UNIT PRICE    TOTAL",
        "LAP001     Laptop            2      50000.00      100000.00",
        "MOU001     Wireless Mouse    5      500.00        2500.00",
        "",
        "Subtotal: 102500.00",
        "GST: 18450.00",
        "Grand Total: 120950.00",
    ]

    document = pymupdf.open()
    page = document.new_page(width=595, height=842)

    y_position = 65

    for line in invoice_text:
        page.insert_text(
            (50, y_position),
            line,
            fontname="cour",
            fontsize=10,
        )
        y_position += 20

    document.save(OUTPUT_FILE)
    document.close()

    print("SAMPLE INVOICE CREATED SUCCESSFULLY")
    print("Location:", OUTPUT_FILE)


if __name__ == "__main__":
    create_sample_invoice()
