
from decimal import Decimal

from sqlalchemy import func

from database.db import SessionLocal
from database.models import (
    Invoice,
    InvoiceLine,
    PurchaseOrder,
    PurchaseOrderLine,
)


class POMatchingError(Exception):
    """Raised when PO matching cannot be completed."""


def normalize_text(value: str | None) -> str:
    """Normalize text for case-insensitive comparisons."""
    return (value or "").strip().casefold()


def get_previously_approved_quantity(
    db,
    po_number: str,
    item_code: str,
    current_invoice_id: int,
) -> Decimal:
    """
    Calculate the quantity already consumed by other approved
    invoices against the same PO and item code.

    PENDING, REVIEW and REJECT invoices are excluded.
    The current invoice is excluded to prevent double counting.
    """

    approved_quantity = (
        db.query(
            func.coalesce(
                func.sum(InvoiceLine.quantity),
                0,
            )
        )
        .join(
            Invoice,
            Invoice.id == InvoiceLine.invoice_id,
        )
        .filter(
            Invoice.po_number == po_number,
            func.upper(Invoice.status) == "APPROVED",
            Invoice.id != current_invoice_id,
            InvoiceLine.item_code == item_code,
        )
        .scalar()
    )

    return Decimal(str(approved_quantity or 0))


def match_invoice_to_po(invoice_id: int) -> dict:
    """
    Match a stored invoice against its purchase order.

    Checks:
    - PO existence
    - Vendor consistency
    - Currency consistency
    - Item code matching
    - Unit price matching
    - Tax rate matching when both rates are available
    - Previously approved invoice quantities
    - Remaining PO quantity

    This function does not approve or reject invoices.
    It only identifies matching results and discrepancies.

    Returns a dictionary containing the overall result,
    header checks, line-level results and discrepancies.
    """

    db = SessionLocal()

    try:

        # -------------------------------------------------
        # 1. Retrieve invoice
        # -------------------------------------------------

        invoice = (
            db.query(Invoice)
            .filter(Invoice.id == invoice_id)
            .first()
        )

        if invoice is None:
            raise POMatchingError(
                f"Invoice ID {invoice_id} does not exist."
            )

        result = {
            "invoice_id": invoice.id,
            "invoice_number": invoice.invoice_number,
            "po_number": invoice.po_number,
            "match_status": "MATCHED",
            "matched": True,
            "header_checks": {},
            "line_results": [],
            "issues": [],
        }

        # -------------------------------------------------
        # 2. Check whether PO number exists
        # -------------------------------------------------

        if not invoice.po_number:

            result["match_status"] = "ISSUES_FOUND"
            result["matched"] = False
            result["issues"].append(
                "Invoice does not contain a PO number."
            )

            return result

        purchase_order = (
            db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.po_number == invoice.po_number
            )
            .first()
        )

        if purchase_order is None:

            result["match_status"] = "PO_NOT_FOUND"
            result["matched"] = False
            result["issues"].append(
                f"Purchase order {invoice.po_number} was not found."
            )

            return result

        # -------------------------------------------------
        # 3. Check vendor consistency
        # -------------------------------------------------

        vendor_match = (
            normalize_text(invoice.vendor_name)
            == normalize_text(purchase_order.vendor_name)
        )

        result["header_checks"]["vendor"] = {
            "invoice_vendor": invoice.vendor_name,
            "po_vendor": purchase_order.vendor_name,
            "matched": vendor_match,
        }

        if not vendor_match:
            result["issues"].append(
                "Vendor mismatch: invoice vendor does not "
                "match the purchase order vendor."
            )

        # -------------------------------------------------
        # 4. Check currency consistency
        # -------------------------------------------------

        invoice_currency = (
            invoice.currency or "INR"
        ).upper().strip()

        po_currency = (
            purchase_order.currency or "INR"
        ).upper().strip()

        currency_match = (
            invoice_currency == po_currency
        )

        result["header_checks"]["currency"] = {
            "invoice_currency": invoice_currency,
            "po_currency": po_currency,
            "matched": currency_match,
        }

        if not currency_match:
            result["issues"].append(
                "Currency mismatch between invoice and PO."
            )

        # -------------------------------------------------
        # 5. Load purchase order lines
        # -------------------------------------------------

        po_lines = (
            db.query(PurchaseOrderLine)
            .filter(
                PurchaseOrderLine.purchase_order_id
                == purchase_order.id
            )
            .all()
        )

        po_line_map = {
            line.item_code: line
            for line in po_lines
        }

        # Track quantities already processed within
        # this invoice in case an item appears twice.
        current_invoice_quantities = {}

        # -------------------------------------------------
        # 6. Retrieve invoice lines
        # -------------------------------------------------

        invoice_lines = (
            db.query(InvoiceLine)
            .filter(
                InvoiceLine.invoice_id == invoice.id
            )
            .all()
        )

        if not invoice_lines:
            result["issues"].append(
                "Invoice contains no stored line items."
            )

        # -------------------------------------------------
        # 7. Match each invoice line
        # -------------------------------------------------

        for invoice_line in invoice_lines:

            item_code = invoice_line.item_code

            line_result = {
                "item_code": item_code,
                "description": invoice_line.item_description,
                "matched": False,
                "issues": [],
            }

            # Missing item code
            if not item_code:

                line_result["issues"].append(
                    "Invoice line does not contain an item code."
                )

                result["line_results"].append(line_result)
                result["issues"].append(
                    f"Invoice line '{invoice_line.item_description}' "
                    "has no item code."
                )

                continue

            # Item code not found in PO
            po_line = po_line_map.get(item_code)

            if po_line is None:

                line_result["issues"].append(
                    "Item code does not exist in the purchase order."
                )

                result["line_results"].append(line_result)
                result["issues"].append(
                    f"Item {item_code} is not present in PO "
                    f"{invoice.po_number}."
                )

                continue

            # -------------------------------------------------
            # 8. Check unit price
            # -------------------------------------------------

            price_match = (
                invoice_line.unit_price == po_line.unit_price
            )

            if not price_match:

                line_result["issues"].append(
                    "Invoice unit price does not match PO unit price."
                )

                result["issues"].append(
                    f"Price mismatch for {item_code}: "
                    f"invoice={invoice_line.unit_price}, "
                    f"PO={po_line.unit_price}."
                )

            # -------------------------------------------------
            # 9. Check tax rate when available
            # -------------------------------------------------

            tax_match = None

            if (
                invoice_line.tax_rate is not None
                and po_line.tax_rate is not None
            ):

                tax_match = (
                    invoice_line.tax_rate == po_line.tax_rate
                )

                if not tax_match:

                    line_result["issues"].append(
                        "Invoice tax rate does not match PO tax rate."
                    )

                    result["issues"].append(
                        f"Tax rate mismatch for {item_code}: "
                        f"invoice={invoice_line.tax_rate}, "
                        f"PO={po_line.tax_rate}."
                    )

            # -------------------------------------------------
            # 10. Calculate previously approved quantity
            # -------------------------------------------------

            previously_approved = (
                get_previously_approved_quantity(
                    db=db,
                    po_number=invoice.po_number,
                    item_code=item_code,
                    current_invoice_id=invoice.id,
                )
            )

            ordered_quantity = Decimal(
                str(po_line.ordered_quantity)
            )

            invoiced_quantity = Decimal(
                str(invoice_line.quantity)
            )

            already_in_current_invoice = (
                current_invoice_quantities.get(
                    item_code,
                    Decimal(0),
                )
            )

            remaining_before_invoice = (
                ordered_quantity
                - previously_approved
                - already_in_current_invoice
            )

            # Update current invoice consumption.
            current_invoice_quantities[item_code] = (
                already_in_current_invoice + invoiced_quantity
            )

            remaining_after_invoice = (
                ordered_quantity
                - previously_approved
                - current_invoice_quantities[item_code]
            )

            # -------------------------------------------------
            # 11. Check remaining PO quantity
            # -------------------------------------------------

            quantity_match = (
                invoiced_quantity <= remaining_before_invoice
            )

            if not quantity_match:

                line_result["issues"].append(
                    "Invoiced quantity exceeds remaining PO quantity."
                )

                result["issues"].append(
                    f"Quantity exceeded for {item_code}: "
                    f"invoiced={invoiced_quantity}, "
                    f"remaining={remaining_before_invoice}."
                )

            # -------------------------------------------------
            # 12. Store line-level result
            # -------------------------------------------------

            line_result.update(
                {
                    "po_description": po_line.item_description,
                    "invoice_quantity": invoiced_quantity,
                    "ordered_quantity": ordered_quantity,
                    "previously_approved_quantity": previously_approved,
                    "remaining_before_invoice": remaining_before_invoice,
                    "remaining_after_invoice": remaining_after_invoice,
                    "invoice_unit_price": invoice_line.unit_price,
                    "po_unit_price": po_line.unit_price,
                    "price_match": price_match,
                    "quantity_match": quantity_match,
                    "tax_match": tax_match,
                    "matched": (
                        price_match
                        and quantity_match
                        and tax_match is not False
                        and not line_result["issues"]
                    ),
                }
            )

            result["line_results"].append(line_result)

        # -------------------------------------------------
        # 13. Final matching result
        # -------------------------------------------------

        result["matched"] = len(result["issues"]) == 0

        result["match_status"] = (
            "MATCHED"
            if result["matched"]
            else "ISSUES_FOUND"
        )

        return result

    finally:
        db.close()


# =========================================================
# STANDALONE TEST
# =========================================================

if __name__ == "__main__":

    import json
    from decimal import Decimal

    invoice_id = 1

    try:

        print("PURCHASE ORDER MATCHING")
        print("-----------------------")

        matching_result = match_invoice_to_po(invoice_id)

        print(
            json.dumps(
                matching_result,
                indent=4,
                default=str,
            )
        )

        print("\nMATCHING SUMMARY")
        print("----------------")

        print(
            "Invoice:",
            matching_result["invoice_number"],
        )

        print(
            "PO:",
            matching_result["po_number"],
        )

        print(
            "Status:",
            matching_result["match_status"],
        )

        print(
            "Matched:",
            matching_result["matched"],
        )

        print(
            "Issues:",
            len(matching_result["issues"]),
        )

        for line in matching_result["line_results"]:

            print(
                line["item_code"],
                "| Matched:",
                line["matched"],
                "| Remaining:",
                line.get("remaining_after_invoice", "N/A"),
            )

    except POMatchingError as error:

        print("PO MATCHING FAILED:", error)

    except Exception as error:

        print("UNEXPECTED ERROR:", error)
        raise
