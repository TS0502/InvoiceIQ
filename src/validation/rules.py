
from decimal import ROUND_HALF_UP, Decimal

from database.db import SessionLocal
from database.models import (
    AuditLog,
    Invoice,
    InvoiceLine,
    PurchaseOrder,
)
from src.matching.po_matcher import match_invoice_to_po

MONEY_TOLERANCE = Decimal("1.00")


class InvoiceValidationError(Exception):
    """Raised when invoice validation cannot be completed."""


def money(value):
    """Round a monetary value to two decimal places."""
    return Decimal(str(value or 0)).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )


def validate_invoice(invoice_id):
    """
    Run PO matching and financial checks, then assign
    APPROVE, REVIEW or REJECT.

    Only APPROVED invoices consume PO capacity.
    """

    db = SessionLocal()

    try:
        invoice = (
            db.query(Invoice)
            .filter(Invoice.id == invoice_id)
            .first()
        )

        if invoice is None:
            raise InvoiceValidationError(
                f"Invoice ID {invoice_id} does not exist."
            )

        if invoice.status in {"APPROVED", "REJECTED"}:
            raise InvoiceValidationError(
                f"Invoice already has a final decision: {invoice.status}."
            )

        # Step 1: Match the invoice against its purchase order.
        matching = match_invoice_to_po(invoice_id)

        issues = list(matching.get("issues", []))
        rejection_reasons = []

        if matching["match_status"] == "PO_NOT_FOUND":
            rejection_reasons.append(
                "The referenced purchase order does not exist."
            )

        for issue in issues:
            issue_lower = issue.lower()

            if "vendor mismatch" in issue_lower or "currency mismatch" in issue_lower:
                rejection_reasons.append(issue)

        # Step 2: Retrieve invoice and PO line details.
        invoice_lines = (
            db.query(InvoiceLine)
            .filter(InvoiceLine.invoice_id == invoice_id)
            .all()
        )

        purchase_order = (
            db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.po_number == invoice.po_number
            )
            .first()
        )

        po_lines = {}

        if purchase_order:
            po_lines = {
                line.item_code: line
                for line in purchase_order.lines
            }

        # Step 3: Validate invoice subtotal.
        calculated_subtotal = sum(
            (money(line.line_total) for line in invoice_lines),
            Decimal("0.00"),
        )

        declared_subtotal = money(invoice.subtotal)

        if abs(calculated_subtotal - declared_subtotal) > MONEY_TOLERANCE:
            issues.append(
                "Subtotal discrepancy: "
                f"invoice={declared_subtotal}, "
                f"calculated={calculated_subtotal}."
            )

        # Step 4: Calculate expected tax using PO tax rates.
        expected_tax = Decimal("0.00")
        tax_calculation_complete = True

        for line in invoice_lines:
            po_line = po_lines.get(line.item_code)

            if po_line is None or po_line.tax_rate is None:
                tax_calculation_complete = False
                continue

            line_tax = (
                money(line.line_total)
                * Decimal(str(po_line.tax_rate))
                / Decimal(100)
            )

            expected_tax += line_tax

        expected_tax = money(expected_tax)
        declared_tax = money(invoice.tax_amount)

        if not tax_calculation_complete:
            issues.append(
                "Tax validation incomplete: one or more PO tax rates "
                "are unavailable."
            )
        elif abs(expected_tax - declared_tax) > MONEY_TOLERANCE:
            issues.append(
                "Tax discrepancy: "
                f"invoice={declared_tax}, "
                f"calculated={expected_tax}."
            )

        # Step 5: Validate grand total.
        calculated_total = money(
            declared_subtotal + declared_tax
        )

        declared_total = money(invoice.total_amount)

        if abs(calculated_total - declared_total) > MONEY_TOLERANCE:
            issues.append(
                "Grand total discrepancy: "
                f"invoice={declared_total}, "
                f"calculated={calculated_total}."
            )

        # Step 6: Determine the final decision.
        if rejection_reasons:
            decision = "REJECT"
            reasons = rejection_reasons

        elif issues:
            decision = "REVIEW"
            reasons = issues

        else:
            decision = "APPROVE"
            reasons = [
                "Purchase order matching and all financial "
                "validation checks passed."
            ]

        # Step 7: Persist decision and audit trail.
        decision_reason = " ".join(reasons)

        invoice.status = decision
        invoice.decision_reason = decision_reason

        audit = AuditLog(
            invoice_id=invoice.id,
            action="VALIDATION_COMPLETED",
            decision=decision,
            reason=decision_reason,
        )

        db.add(audit)
        db.commit()

        return {
            "invoice_id": invoice.id,
            "invoice_number": invoice.invoice_number,
            "decision": decision,
            "reasons": reasons,
            "matching_status": matching["match_status"],
            "matching_issues": issues,
            "financial_checks": {
                "declared_subtotal": str(declared_subtotal),
                "calculated_subtotal": str(calculated_subtotal),
                "declared_tax": str(declared_tax),
                "calculated_tax": (
                    str(expected_tax)
                    if tax_calculation_complete
                    else None
                ),
                "declared_total": str(declared_total),
                "calculated_total": str(calculated_total),
            },
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    import json

    result = validate_invoice(1)

    print("\nINVOICE VALIDATION RESULT")
    print("=========================")
    print(json.dumps(result, indent=4))
