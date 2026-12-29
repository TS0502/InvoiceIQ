
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from database.db import Base


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id = Column(Integer, primary_key=True, index=True)

    po_number = Column(String(50), unique=True, nullable=False, index=True)
    vendor_name = Column(String(200), nullable=False)
    po_date = Column(String(20))
    currency = Column(String(3), default="INR")

    lines = relationship(
        "PurchaseOrderLine",
        back_populates="purchase_order",
        cascade="all, delete-orphan",
    )


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"

    id = Column(Integer, primary_key=True, index=True)

    purchase_order_id = Column(
        Integer,
        ForeignKey("purchase_orders.id"),
        nullable=False,
    )

    item_code = Column(String(50), nullable=False)
    item_description = Column(String(300))

    ordered_quantity = Column(Numeric(14, 3), nullable=False)
    unit_price = Column(Numeric(14, 2), nullable=False)
    tax_rate = Column(Numeric(6, 3), default=Decimal("18.000"))

    purchase_order = relationship(
        "PurchaseOrder",
        back_populates="lines",
    )

    __table_args__ = (
        UniqueConstraint(
            "purchase_order_id",
            "item_code",
            name="uq_po_item",
        ),
    )


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, index=True)

    vendor_name = Column(String(200), nullable=False)
    invoice_number = Column(String(100), nullable=False, index=True)
    invoice_date = Column(String(20))
    po_number = Column(String(50), index=True)

    currency = Column(String(3), default="INR")

    subtotal = Column(Numeric(14, 2))
    tax_amount = Column(Numeric(14, 2))
    total_amount = Column(Numeric(14, 2))

    file_name = Column(String(255))
    file_hash = Column(String(64), unique=True, index=True)

    status = Column(String(20), default="PENDING")
    decision_reason = Column(Text)

    uploaded_at = Column(DateTime, default=datetime.utcnow)

    lines = relationship(
        "InvoiceLine",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )

    audit_logs = relationship(
        "AuditLog",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    id = Column(Integer, primary_key=True, index=True)

    invoice_id = Column(
        Integer,
        ForeignKey("invoices.id"),
        nullable=False,
    )

    item_code = Column(String(50))
    item_description = Column(String(300))

    quantity = Column(Numeric(14, 3), nullable=False)
    unit_price = Column(Numeric(14, 2), nullable=False)
    line_total = Column(Numeric(14, 2), nullable=False)
    tax_rate = Column(Numeric(6, 3))

    invoice = relationship(
        "Invoice",
        back_populates="lines",
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)

    invoice_id = Column(
        Integer,
        ForeignKey("invoices.id"),
        nullable=False,
    )

    action = Column(String(100), nullable=False)
    decision = Column(String(20))
    reason = Column(Text)

    created_at = Column(DateTime, default=datetime.utcnow)

    invoice = relationship(
        "Invoice",
        back_populates="audit_logs",
    )
