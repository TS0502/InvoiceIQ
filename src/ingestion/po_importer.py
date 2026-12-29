
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from database.db import SessionLocal
from database.models import PurchaseOrder, PurchaseOrderLine


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CSV_PATH = PROJECT_ROOT / "data" / "sample_po_register.csv"

REQUIRED_COLUMNS = {
    "po_number",
    "vendor_name",
    "po_date",
    "currency",
    "item_code",
    "item_description",
    "ordered_quantity",
    "unit_price",
    "tax_rate",
}


def import_po_register(csv_path=DEFAULT_CSV_PATH):
    """Import purchase orders and line items from a CSV register."""

    csv_path = Path(csv_path)

    if not csv_path.exists():
        raise FileNotFoundError(f"PO register not found: {csv_path}")

    with csv_path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        if not reader.fieldnames:
            raise ValueError("The PO register is empty.")

        missing = REQUIRED_COLUMNS - set(reader.fieldnames)

        if missing:
            raise ValueError(f"Missing CSV columns: {sorted(missing)}")

        rows = list(reader)

    if not rows:
        raise ValueError("The PO register contains no data rows.")

    grouped = {}
    seen_lines = set()

    # Validate and group CSV rows by purchase order.
    for row_number, row in enumerate(rows, start=2):
        po_number = row["po_number"].strip()
        vendor_name = row["vendor_name"].strip()
        currency = row["currency"].strip().upper()
        item_code = row["item_code"].strip()
        description = row["item_description"].strip()

        if not all([
            po_number,
            vendor_name,
            currency,
            item_code,
            description,
        ]):
            raise ValueError(
                f"Missing required value at CSV row {row_number}."
            )

        try:
            po_date = date.fromisoformat(row["po_date"].strip())
            quantity = Decimal(row["ordered_quantity"])
            unit_price = Decimal(row["unit_price"])
            tax_rate = Decimal(row["tax_rate"])

        except (ValueError, InvalidOperation):
            raise ValueError(
                f"Invalid date or numeric value at CSV row {row_number}."
            )

        if quantity <= 0 or unit_price < 0:
            raise ValueError(
                f"Invalid quantity or unit price at row {row_number}."
            )

        if not (0 <= tax_rate <= 100):
            raise ValueError(
                f"Invalid tax rate at CSV row {row_number}."
            )

        line_key = (po_number, item_code)

        if line_key in seen_lines:
            raise ValueError(
                f"Duplicate item code {item_code} in PO {po_number}."
            )

        seen_lines.add(line_key)

        header = (vendor_name, po_date, currency)

        if po_number not in grouped:
            grouped[po_number] = {
                "header": header,
                "lines": [],
            }

        elif grouped[po_number]["header"] != header:
            raise ValueError(
                f"Inconsistent vendor, date, or currency "
                f"for PO {po_number}."
            )

        grouped[po_number]["lines"].append({
            "item_code": item_code,
            "description": description,
            "ordered_quantity": quantity,
            "unit_price": unit_price,
            "tax_rate": tax_rate,
        })

    db = SessionLocal()

    try:
        for po_number, data in grouped.items():
            vendor_name, po_date, currency = data["header"]

            po = (
                db.query(PurchaseOrder)
                .filter_by(po_number=po_number)
                .first()
            )

            if po is None:
                po = PurchaseOrder(
                    po_number=po_number,
                    vendor_name=vendor_name,
                    po_date=po_date,
                    currency=currency,
                )

                db.add(po)
                db.flush()

            else:
                po.vendor_name = vendor_name
                po.po_date = po_date
                po.currency = currency

                # Replace existing lines during re-import.
                db.query(PurchaseOrderLine).filter_by(
                    purchase_order_id=po.id
                ).delete(synchronize_session=False)

            for line in data["lines"]:
                db.add(
                    PurchaseOrderLine(
                        purchase_order_id=po.id,
                        item_code=line["item_code"],
                        item_description=line["description"],
                        ordered_quantity=line["ordered_quantity"],
                        unit_price=line["unit_price"],
                        tax_rate=line["tax_rate"],
                    )
                )

        db.commit()

        return {
            "purchase_orders": len(grouped),
            "line_items": len(rows),
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    result = import_po_register()

    print("PO REGISTER IMPORT SUCCESSFUL")
    print(f"Purchase orders imported: {result['purchase_orders']}")
    print(f"Line items imported: {result['line_items']}")
