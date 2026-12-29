
from pathlib import Path

# =========================================================
# PROJECT PATHS
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_ROOT / "data"
SAMPLE_INVOICES_DIR = DATA_DIR / "sample_invoices"

DATABASE_DIR = DATA_DIR
DATABASE_PATH = DATABASE_DIR / "invoiceiq.db"

PO_REGISTER_PATH = DATA_DIR / "sample_po_register.csv"


# =========================================================
# APPLICATION SETTINGS
# =========================================================

APP_NAME = "InvoiceIQ"
APP_VERSION = "1.0.0"

MAX_UPLOAD_SIZE_MB = 15

ALLOWED_INVOICE_EXTENSIONS = [".pdf"]


# =========================================================
# CURRENCY SETTINGS
# =========================================================

DEFAULT_CURRENCY = "INR"

SUPPORTED_CURRENCIES = [
    "INR",
    "USD",
    "EUR",
    "GBP",
]


# =========================================================
# DIRECTORY INITIALISATION
# =========================================================

DATA_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE_INVOICES_DIR.mkdir(parents=True, exist_ok=True)
