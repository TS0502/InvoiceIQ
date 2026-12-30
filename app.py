from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd
import streamlit as st

try:
    import plotly.express as px

    HAS_PLOTLY = True
except ModuleNotFoundError:
    px = None
    HAS_PLOTLY = False

from config.settings import (
    APP_NAME,
    APP_VERSION,
    DEFAULT_CURRENCY,
    MAX_UPLOAD_SIZE_MB,
    PO_REGISTER_PATH,
)
from database.db import SessionLocal, init_db
from database.models import (
    AuditLog,
    Invoice,
    PurchaseOrder,
    PurchaseOrderLine,
)
from src.extraction.text_extractor import extract_invoice_text
from src.ingestion.invoice_reader import (
    DuplicateInvoiceError,
    read_invoice,
)
from src.ingestion.invoice_service import (
    InvoiceAlreadyExistsError,
    save_invoice,
)
from src.ingestion.po_importer import import_po_register
from src.validation.rules import validate_invoice


# =========================================================
# 1. PAGE CONFIGURATION
# =========================================================

st.set_page_config(
    page_title=APP_NAME,
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)


# =========================================================
# 2. DATABASE INITIALISATION
# =========================================================

@st.cache_resource
def initialise_application():
    init_db()

    db = SessionLocal()

    try:
        po_count = db.query(PurchaseOrder).count()

    finally:
        db.close()

    if po_count == 0:
        if not PO_REGISTER_PATH.exists():
            raise FileNotFoundError(
                f"PO register not found: {PO_REGISTER_PATH}"
            )

        import_po_register(PO_REGISTER_PATH)

    return True


try:
    initialise_application()

except Exception as error:
    st.error(f"Application initialisation failed: {error}")
    st.stop()


# =========================================================
# 3. GENERAL HELPERS
# =========================================================

def get_database_session():
    return SessionLocal()


def format_currency(value, currency=DEFAULT_CURRENCY):
    if value is None:
        return "—"

    return f"{currency} {Decimal(str(value)):,.2f}"


def status_badge(status):
    colours = {
        "APPROVE": "green",
        "APPROVED": "green",
        "REVIEW": "orange",
        "REJECT": "red",
        "REJECTED": "red",
        "PENDING": "blue",
    }

    colour = colours.get(status, "gray")

    st.markdown(
        f":{colour}[**{status}**]"
    )


def get_invoice_counts(db):
    return {
        "total": db.query(Invoice).count(),
        "approved": db.query(Invoice).filter(
            Invoice.status.in_(["APPROVE", "APPROVED"])
        ).count(),
        "review": db.query(Invoice).filter(
            Invoice.status == "REVIEW"
        ).count(),
        "rejected": db.query(Invoice).filter(
            Invoice.status.in_(["REJECT", "REJECTED"])
        ).count(),
        "pending": db.query(Invoice).filter(
            Invoice.status == "PENDING"
        ).count(),
    }


# =========================================================
# 4. SIDEBAR NAVIGATION
# =========================================================

with st.sidebar:

    st.title("InvoiceIQ")

    st.caption(f"Accounts Payable Automation | v{APP_VERSION}")

    st.divider()

    page = st.radio(
        "Navigation",
        [
            "Overview",
            "Process Invoice",
            "Invoice History",
            "Purchase Orders",
        ],
    )

    st.divider()

    st.caption("Automated invoice processing")
    st.caption("Deterministic validation engine")


# =========================================================
# 5. PAGE: OVERVIEW
# =========================================================

if page == "Overview":

    st.title("Accounts Payable Overview")

    st.caption(
        "Monitor invoice processing, validation outcomes "
        "and purchase order activity."
    )

    db = get_database_session()

    try:
        counts = get_invoice_counts(db)

        total_po = db.query(PurchaseOrder).count()

        total_po_lines = db.query(
            PurchaseOrderLine
        ).count()

        col1, col2, col3, col4, col5 = st.columns(5)

        col1.metric("Total Invoices", counts["total"])
        col2.metric("Approved", counts["approved"])
        col3.metric("Under Review", counts["review"])
        col4.metric("Rejected", counts["rejected"])
        col5.metric("Pending", counts["pending"])

        st.divider()

        left, right = st.columns(2)

        with left:

            st.subheader("Processing Distribution")

            distribution = pd.DataFrame({
                "Decision": [
                    "Approved",
                    "Review",
                    "Rejected",
                    "Pending",
                ],
                "Invoices": [
                    counts["approved"],
                    counts["review"],
                    counts["rejected"],
                    counts["pending"],
                ],
            })

            if counts["total"] > 0:
                if HAS_PLOTLY:
                    fig = px.bar(
                        distribution,
                        x="Decision",
                        y="Invoices",
                        color="Decision",
                        color_discrete_map={
                            "Approved": "#2e7d32",
                            "Review": "#ed6c02",
                            "Rejected": "#c62828",
                            "Pending": "#1565c0",
                        },
                    )
                    fig.update_layout(
                        showlegend=False,
                        margin={"l": 10, "r": 10, "t": 20, "b": 40},
                        xaxis={"tickangle": 0},
                        yaxis={"dtick": 1},
                    )
                    st.plotly_chart(fig, width="stretch")
                else:
                    st.bar_chart(
                        distribution.set_index("Decision")["Invoices"],
                        width="stretch",
                    )

            else:
                st.info("No invoices processed yet.")

        with right:

            st.subheader("Purchase Order Register")

            st.metric("Purchase Orders", total_po)
            st.metric("PO Line Items", total_po_lines)

            st.caption(
                "Purchase order information is maintained "
                "in the local SQLite database."
            )

        st.divider()

        st.subheader("Recent Invoice Activity")

        recent_invoices = (
            db.query(Invoice)
            .order_by(Invoice.uploaded_at.desc())
            .limit(10)
            .all()
        )

        if recent_invoices:

            recent_data = []

            for invoice in recent_invoices:
                recent_data.append({
                    "Invoice Number": invoice.invoice_number,
                    "Vendor": invoice.vendor_name,
                    "PO Number": invoice.po_number,
                    "Amount": format_currency(
                        invoice.total_amount,
                        invoice.currency,
                    ),
                    "Status": invoice.status,
                })

            st.dataframe(
                pd.DataFrame(recent_data),
                width="stretch",
                hide_index=True,
            )

        else:
            st.info(
                "No invoices have been uploaded. "
                "Start by processing your first invoice."
            )

    finally:
        db.close()


# =========================================================
# 6. PAGE: PROCESS INVOICE
# =========================================================

elif page == "Process Invoice":

    st.title("Process Supplier Invoice")

    st.caption(
        "Upload a supplier invoice to extract information, "
        "match it against a purchase order and validate it."
    )

    uploaded_file = st.file_uploader(
        "Upload invoice PDF",
        type=["pdf"],
        help=f"Maximum file size: {MAX_UPLOAD_SIZE_MB} MB",
    )

    if uploaded_file is not None:

        file_size = len(uploaded_file.getvalue())

        st.write(
            f"**File:** {uploaded_file.name}"
        )

        st.write(
            f"**Size:** {file_size / 1024:.2f} KB"
        )

        if file_size > MAX_UPLOAD_SIZE_MB * 1024 * 1024:

            st.error(
                f"File exceeds the {MAX_UPLOAD_SIZE_MB} MB limit."
            )

        else:

            if st.button(
                "Process Invoice",
                type="primary",
                width="stretch",
            ):

                temporary_path = None

                try:

                    with NamedTemporaryFile(
                        suffix=".pdf",
                        delete=False,
                    ) as temporary_file:

                        temporary_file.write(
                            uploaded_file.getvalue()
                        )

                        temporary_path = Path(
                            temporary_file.name
                        )

                    with st.spinner(
                        "Extracting and validating invoice..."
                    ):

                        metadata = read_invoice(temporary_path)

                        invoice_data = extract_invoice_text(
                            metadata["extracted_text"]
                        )

                        invoice_id = save_invoice(
                            invoice_data,
                            metadata,
                        )

                        result = validate_invoice(invoice_id)

                    st.success(
                        "Invoice processed successfully."
                    )

                    st.session_state["last_invoice_id"] = invoice_id
                    st.session_state["last_result"] = result
                    st.session_state["last_invoice_data"] = invoice_data

                except (
                    DuplicateInvoiceError,
                    InvoiceAlreadyExistsError,
                ) as error:

                    st.warning(str(error))

                except Exception as error:

                    st.error(
                        f"Invoice processing failed: {error}"
                    )

                finally:

                    if temporary_path and temporary_path.exists():
                        temporary_path.unlink()

    if "last_invoice_id" in st.session_state:

        invoice_id = st.session_state["last_invoice_id"]
        result = st.session_state["last_result"]
        invoice_data = st.session_state["last_invoice_data"]

        st.divider()

        st.subheader("Processing Result")

        decision = result["decision"]

        if decision == "APPROVE":
            st.success("Invoice approved by the validation engine.")

        elif decision == "REVIEW":
            st.warning("Invoice requires manual review.")

        else:
            st.error("Invoice rejected by the validation engine.")

        status_badge(decision)

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Invoice Number",
            invoice_data.invoice_number or "Not extracted",
        )

        col2.metric(
            "Purchase Order",
            invoice_data.po_number or "Not extracted",
        )

        col3.metric(
            "Invoice Total",
            format_currency(
                invoice_data.total_amount,
                invoice_data.currency or DEFAULT_CURRENCY,
            ),
        )

        st.subheader("Extracted Invoice Details")

        details = {
            "Vendor": invoice_data.vendor_name,
            "Invoice Number": invoice_data.invoice_number,
            "Invoice Date": str(invoice_data.invoice_date),
            "PO Number": invoice_data.po_number,
            "Currency": invoice_data.currency,
            "Subtotal": format_currency(
                invoice_data.subtotal,
                invoice_data.currency,
            ),
            "Tax": format_currency(
                invoice_data.tax_amount,
                invoice_data.currency,
            ),
            "Grand Total": format_currency(
                invoice_data.total_amount,
                invoice_data.currency,
            ),
        }

        st.dataframe(
            pd.DataFrame(
                list(details.items()),
                columns=["Field", "Extracted Value"],
            ),
            width="stretch",
            hide_index=True,
        )

        st.subheader("Extracted Line Items")

        line_data = []

        for item in invoice_data.line_items:

            line_data.append({
                "Item Code": item.item_code,
                "Description": item.description,
                "Quantity": float(item.quantity),
                "Unit Price": float(item.unit_price),
                "Line Total": float(item.line_total),
            })

        st.dataframe(
            pd.DataFrame(line_data),
            width="stretch",
            hide_index=True,
        )

        st.subheader("Validation Details")

        reasons = result.get("reasons", [])

        if reasons:

            for reason in reasons:
                st.write(f"- {reason}")

        else:
            st.info("No validation issues reported.")

        with st.expander("View complete validation result"):

            st.json(result)


# =========================================================
# 7. PAGE: INVOICE HISTORY
# =========================================================

elif page == "Invoice History":

    st.title("Invoice Processing History")

    db = get_database_session()

    try:

        invoices = (
            db.query(Invoice)
            .order_by(Invoice.uploaded_at.desc())
            .all()
        )

        if not invoices:

            st.info("No invoices have been uploaded yet.")

        else:

            history = []

            for invoice in invoices:

                history.append({
                    "ID": invoice.id,
                    "Vendor": invoice.vendor_name,
                    "Invoice Number": invoice.invoice_number,
                    "Invoice Date": invoice.invoice_date,
                    "PO Number": invoice.po_number,
                    "Currency": invoice.currency,
                    "Total": format_currency(
                        invoice.total_amount,
                        invoice.currency,
                    ),
                    "Status": invoice.status,
                    "Uploaded": str(invoice.uploaded_at),
                })

            history_df = pd.DataFrame(history)

            search = st.text_input(
                "Search vendor, invoice or PO number"
            )

            if search:

                mask = history_df.astype(str).apply(
                    lambda column: column.str.contains(
                        search,
                        case=False,
                        na=False,
                    )
                ).any(axis=1)

                history_df = history_df[mask]

            st.dataframe(
                history_df,
                width="stretch",
                hide_index=True,
            )

            st.divider()

            selected_id = st.selectbox(
                "Inspect invoice",
                options=[invoice.id for invoice in invoices],
            )

            selected_invoice = db.get(Invoice, selected_id)

            if selected_invoice:

                st.subheader(
                    f"Invoice #{selected_invoice.id}"
                )

                st.write(
                    f"**Decision:** {selected_invoice.status}"
                )

                st.write(
                    f"**Reason:** {selected_invoice.decision_reason}"
                )

                st.subheader("Audit Trail")

                logs = (
                    db.query(AuditLog)
                    .filter_by(invoice_id=selected_invoice.id)
                    .order_by(AuditLog.created_at.asc())
                    .all()
                )

                audit_data = []

                for log in logs:

                    audit_data.append({
                        "Action": log.action,
                        "Decision": log.decision,
                        "Reason": log.reason,
                        "Timestamp": str(log.created_at),
                    })

                st.dataframe(
                    pd.DataFrame(audit_data),
                    width="stretch",
                    hide_index=True,
                )

    finally:
        db.close()


# =========================================================
# 8. PAGE: PURCHASE ORDERS
# =========================================================

elif page == "Purchase Orders":

    st.title("Purchase Order Register")

    db = get_database_session()

    try:

        purchase_orders = (
            db.query(PurchaseOrder)
            .order_by(PurchaseOrder.po_number)
            .all()
        )

        if not purchase_orders:

            st.warning("No purchase orders found.")

        else:

            po_data = []

            for po in purchase_orders:

                line_count = len(po.lines)

                po_data.append({
                    "PO Number": po.po_number,
                    "Vendor": po.vendor_name,
                    "PO Date": str(po.po_date),
                    "Currency": po.currency,
                    "Line Items": line_count,
                })

            st.dataframe(
                pd.DataFrame(po_data),
                width="stretch",
                hide_index=True,
            )

            st.divider()

            selected_po_number = st.selectbox(
                "Inspect purchase order",
                options=[
                    po.po_number
                    for po in purchase_orders
                ],
            )

            selected_po = (
                db.query(PurchaseOrder)
                .filter_by(po_number=selected_po_number)
                .first()
            )

            if selected_po:

                st.subheader(
                    f"Purchase Order: {selected_po.po_number}"
                )

                st.write(
                    f"**Vendor:** {selected_po.vendor_name}"
                )

                st.write(
                    f"**PO Date:** {selected_po.po_date}"
                )

                line_data = []

                for line in selected_po.lines:

                    line_data.append({
                        "Item Code": line.item_code,
                        "Description": line.item_description,
                        "Ordered Quantity": float(
                            line.ordered_quantity
                        ),
                        "Unit Price": float(line.unit_price),
                        "Tax Rate (%)": float(line.tax_rate),
                    })

                st.dataframe(
                    pd.DataFrame(line_data),
                    width="stretch",
                    hide_index=True,
                )

    finally:
        db.close()


# =========================================================
# 9. FOOTER
# =========================================================

st.sidebar.divider()

st.sidebar.caption(
    "InvoiceIQ | Automated AP Processing"
)

st.sidebar.caption(
    "Decisions generated through deterministic validation rules."
)