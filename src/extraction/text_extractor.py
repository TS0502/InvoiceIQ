
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from dateutil import parser as date_parser
from pydantic import BaseModel, ConfigDict, Field

# =========================================================
# 1. PYDANTIC DATA MODELS
# =========================================================

class InvoiceLineItem(BaseModel):
    """Structured representation of an invoice line item."""

    model_config = ConfigDict(str_strip_whitespace=True)

    item_code: str | None = None
    description: str
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    line_total: Decimal | None = None
    tax_rate: Decimal | None = None


class InvoiceData(BaseModel):
    """Structured representation of an extracted supplier invoice."""

    model_config = ConfigDict(str_strip_whitespace=True)

    vendor_name: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    po_number: str | None = None
    currency: str | None = None

    subtotal: Decimal | None = None
    tax_amount: Decimal | None = None
    total_amount: Decimal | None = None

    line_items: list[InvoiceLineItem] = Field(default_factory=list)


# =========================================================
# 2. TEXT NORMALIZATION AND HELPER FUNCTIONS
# =========================================================

def clean_text(text: str) -> str:
    """Normalize whitespace and remove unnecessary indentation."""

    text = text.replace("\r\n", "\n").replace("\r", "\n")

    lines = [
        re.sub(r"[ \t]+", " ", line).strip()
        for line in text.splitlines()
    ]

    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def extract_field(
    text: str,
    patterns: list[str],
) -> str | None:
    """Extract the first matching labeled field."""

    for pattern in patterns:
        match = re.search(
            pattern,
            text,
            flags=re.IGNORECASE | re.MULTILINE,
        )

        if match:
            value = match.group(1).strip()

            if value:
                return value

    return None


def parse_decimal(value: str | None) -> Decimal | None:
    """Convert a numeric or monetary string into Decimal."""

    if not value:
        return None

    cleaned = value.strip()
    cleaned = re.sub(r"[₹$€£,]", "", cleaned)
    cleaned = re.sub(r"\s+", "", cleaned)

    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]

    try:
        return Decimal(cleaned)

    except InvalidOperation:
        return None


def parse_invoice_date(value: str | None) -> date | None:
    """Parse invoice dates without inventing missing information."""

    if not value:
        return None

    try:
        return date_parser.parse(
            value,
            dayfirst=True,
            fuzzy=False,
        ).date()

    except (ValueError, OverflowError):
        return None


# =========================================================
# 3. HEADER FIELD EXTRACTION
# =========================================================

def extract_vendor_name(text: str) -> str | None:
    """Extract vendor name from an explicitly labeled field."""

    return extract_field(
        text,
        [
            r"^(?:Vendor|Supplier|Seller|From)\s*[:\-]\s*(.+)$",
        ],
    )


def extract_invoice_number(text: str) -> str | None:
    """Extract invoice number."""

    return extract_field(
        text,
        [
            r"^(?:Invoice\s*(?:Number|No\.?|#)|Inv\.?\s*No\.?)"
            r"\s*[:#\-]\s*([A-Z0-9][A-Z0-9/\-_]+)$",
        ],
    )


def extract_po_number(text: str) -> str | None:
    """Extract purchase order number."""

    return extract_field(
        text,
        [
            r"^(?:Purchase\s*Order(?:\s*(?:Number|No\.?|#))?|"
            r"PO\s*(?:Number|No\.?|#))"
            r"\s*[:#\-]\s*([A-Z0-9][A-Z0-9/\-_]+)$",
        ],
    )


def extract_currency(text: str) -> str | None:
    """Identify invoice currency from currency codes or symbols."""

    currency_codes = {
        "INR": r"\bINR\b|₹",
        "USD": r"\bUSD\b|\$",
        "EUR": r"\bEUR\b|€",
        "GBP": r"\bGBP\b|£",
    }

    for currency, pattern in currency_codes.items():
        if re.search(pattern, text, re.IGNORECASE):
            return currency

    return None


def extract_invoice_totals(text: str) -> dict:
    """Extract subtotal, tax amount and total amount."""

    currency_pattern = (
        r"(?:INR|USD|EUR|GBP|₹|\$|€|£)?\s*"
    )

    subtotal_value = extract_field(
        text,
        [
            r"^(?:Sub\s*total|Subtotal)\s*[:\-]?\s*"
            + currency_pattern
            + r"([\d,]+\.?\d*)$",
        ],
    )

    tax_value = extract_field(
        text,
        [
            r"^(?:Tax\s*Amount|Total\s*Tax|GST|VAT)\s*"
            r"[:\-]?\s*"
            + currency_pattern
            + r"([\d,]+\.?\d*)$",
        ],
    )

    total_value = extract_field(
        text,
        [
            r"^(?:Grand\s*Total|Invoice\s*Total|Total\s*Amount|"
            r"Total\s*Due|Amount\s*Due|Total)\s*[:\-]?\s*"
            + currency_pattern
            + r"([\d,]+\.?\d*)$",
        ],
    )

    return {
        "subtotal": parse_decimal(subtotal_value),
        "tax_amount": parse_decimal(tax_value),
        "total_amount": parse_decimal(total_value),
    }


# =========================================================
# 4. LINE ITEM EXTRACTION
# =========================================================

def extract_line_items(text: str) -> list[InvoiceLineItem]:
    """
    Extract line items from rows containing:
    item code, description, quantity, unit price and line total.
    """

    items = []

    number = r"-?\d[\d,]*(?:\.\d+)?"

    pattern = re.compile(
        rf"^\s*"
        rf"(?:(?P<code>[A-Z0-9][A-Z0-9\-_]*)\s+)?"
        rf"(?P<description>.+?)\s+"
        rf"(?P<quantity>{number})\s+"
        rf"(?P<unit_price>{number})\s+"
        rf"(?P<line_total>{number})"
        rf"\s*$"
    )

    for line in text.splitlines():
        match = pattern.match(line)

        if not match:
            continue

        data = match.groupdict()

        description = data["description"].strip()

        if not description:
            continue

        quantity = parse_decimal(data["quantity"])
        unit_price = parse_decimal(data["unit_price"])
        line_total = parse_decimal(data["line_total"])

        if quantity is None or unit_price is None:
            continue

        items.append(
            InvoiceLineItem(
                item_code=data["code"],
                description=description,
                quantity=quantity,
                unit_price=unit_price,
                line_total=line_total,
            )
        )

    return items


# =========================================================
# 5. MAIN EXTRACTION FUNCTION
# =========================================================

def extract_invoice_text(text: str) -> InvoiceData:
    """
    Convert raw invoice text into structured Pydantic data.

    Missing fields remain None.
    No missing information is fabricated.
    """

    if not text or not text.strip():
        raise ValueError(
            "Cannot extract invoice data from empty text."
        )

    normalized_text = clean_text(text)

    invoice_date_value = extract_field(
        normalized_text,
        [
            r"^(?:Invoice\s*Date|Date\s*of\s*Invoice|Date)"
            r"\s*[:\-]\s*(.+)$",
        ],
    )

    totals = extract_invoice_totals(normalized_text)

    return InvoiceData(
        vendor_name=extract_vendor_name(normalized_text),
        invoice_number=extract_invoice_number(normalized_text),
        invoice_date=parse_invoice_date(invoice_date_value),
        po_number=extract_po_number(normalized_text),
        currency=extract_currency(normalized_text),
        subtotal=totals["subtotal"],
        tax_amount=totals["tax_amount"],
        total_amount=totals["total_amount"],
        line_items=extract_line_items(normalized_text),
    )


# =========================================================
# 6. BUILT-IN TEST
# =========================================================

if __name__ == "__main__":

    sample_text = """
        ABC Supplies
        Vendor: ABC Supplies
        Invoice Number: INV-2026-001
        Invoice Date: 15-12-2026
        PO Number: PO1001
        Currency: INR

        LAP001 Laptop 2 50000.00 100000.00
        MOU001 WirelessMouse 5 500.00 2500.00

        Subtotal: 102500.00
        GST: 18450.00
        Grand Total: 120950.00
    """

    result = extract_invoice_text(sample_text)

    print("STRUCTURED INVOICE EXTRACTION")
    print(result.model_dump_json(indent=4))
