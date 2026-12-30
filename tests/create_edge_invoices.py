from pathlib import Path
import pymupdf

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "tests" / "_edge_cases"


def _write_pdf(filename: str, lines: list[str]) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = OUTPUT_DIR / filename

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)

    y_position = 65
    for line in lines:
        page.insert_text((50, y_position), line, fontname="cour", fontsize=10)
        y_position += 20

    doc.save(out_file)
    doc.close()
    return out_file


def create_edge_invoices() -> None:
    cases = {
        "edge_002_price_mismatch.pdf": [
            "ABC SUPPLIES",
            "Vendor: ABC Supplies",
            "Invoice Number: INV-2026-002",
            "Invoice Date: 16-12-2026",
            "PO Number: PO1001",
            "Currency: INR",
            "",
            "ITEM CODE  DESCRIPTION       QTY    UNIT PRICE    TOTAL",
            "LAP001     Laptop            2      55000.00      110000.00",
            "MOU001     Wireless Mouse    5      500.00        2500.00",
            "",
            "Subtotal: 112500.00",
            "GST: 20250.00",
            "Grand Total: 132750.00",
        ],
        "edge_003_qty_mismatch.pdf": [
            "ABC SUPPLIES",
            "Vendor: ABC Supplies",
            "Invoice Number: INV-2026-003",
            "Invoice Date: 17-12-2026",
            "PO Number: PO1001",
            "Currency: INR",
            "",
            "ITEM CODE  DESCRIPTION       QTY    UNIT PRICE    TOTAL",
            "LAP001     Laptop            4      50000.00      200000.00",
            "MOU001     Wireless Mouse    5      500.00        2500.00",
            "",
            "Subtotal: 202500.00",
            "GST: 36450.00",
            "Grand Total: 238950.00",
        ],
        "edge_004_unknown_po.pdf": [
            "ABC SUPPLIES",
            "Vendor: ABC Supplies",
            "Invoice Number: INV-2026-004",
            "Invoice Date: 18-12-2026",
            "PO Number: PO9999",
            "Currency: INR",
            "",
            "ITEM CODE  DESCRIPTION       QTY    UNIT PRICE    TOTAL",
            "LAP001     Laptop            2      50000.00      100000.00",
            "MOU001     Wireless Mouse    5      500.00        2500.00",
            "",
            "Subtotal: 102500.00",
            "GST: 18450.00",
            "Grand Total: 120950.00",
        ],
        "edge_005_vendor_mismatch.pdf": [
            "ROGUE TRADERS",
            "Vendor: Rogue Traders Ltd",
            "Invoice Number: INV-2026-005",
            "Invoice Date: 19-12-2026",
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
        ],
        "edge_006_missing_fields.pdf": [
            "ABC SUPPLIES",
            "Vendor: ABC Supplies",
            "Currency: INR",
            "Grand Total: 0.00",
        ],
    }

    for filename, lines in cases.items():
        path = _write_pdf(filename, lines)
        print("CREATED:", path)


if __name__ == "__main__":
    create_edge_invoices()