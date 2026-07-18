import uuid
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.models import (
    Customer,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    Payment,
    Product,
    Service,
    User,
    utcnow,
)
from backend.app.schemas import InvoiceCreate, PaymentCreate

MONEY = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def create_invoice(db: Session, request: InvoiceCreate, user: User) -> Invoice:
    customer = db.scalar(
        select(Customer)
        .where(
            Customer.id == request.customer_id,
            Customer.organization_id == user.organization_id,
        )
        .with_for_update()
    )
    if not customer:
        raise HTTPException(404, "Customer not found")
    if request.loyalty_points_to_redeem > customer.loyalty_points:
        raise HTTPException(409, "Customer does not have enough loyalty points")

    invoice = Invoice(
        organization_id=user.organization_id,
        customer_id=customer.id,
        created_by_id=user.id,
        loyalty_points_redeemed=request.loyalty_points_to_redeem,
    )
    subtotal = Decimal("0")
    for requested_item in request.items:
        model = Service if requested_item.item_type == "service" else Product
        item = db.scalar(
            select(model).where(
                model.id == requested_item.reference_id,
                model.organization_id == user.organization_id,
                model.active.is_(True),
            )
        )
        if not item:
            raise HTTPException(404, f"{requested_item.item_type.title()} not found")
        unit_price = item.price if requested_item.item_type == "service" else item.retail_price
        line_total = money(unit_price * requested_item.quantity)
        subtotal += line_total
        invoice.items.append(
            InvoiceItem(
                item_type=requested_item.item_type,
                reference_id=item.id,
                description=item.name,
                quantity=requested_item.quantity,
                unit_price=unit_price,
                line_total=line_total,
            )
        )

    loyalty_discount = money(
        Decimal(request.loyalty_points_to_redeem) * Decimal(str(settings.loyalty_redemption_value))
    )
    maximum_discount = subtotal + money(subtotal * request.tax_rate)
    discount = request.discount + loyalty_discount
    if discount > maximum_discount:
        raise HTTPException(422, "Discount cannot exceed invoice amount")
    invoice.subtotal = money(subtotal)
    invoice.tax = money(subtotal * request.tax_rate)
    invoice.discount = money(discount)
    invoice.total = money(invoice.subtotal + invoice.tax - invoice.discount)
    customer.loyalty_points -= request.loyalty_points_to_redeem
    db.add(invoice)
    db.flush()
    return invoice


def add_payment(db: Session, invoice_id: uuid.UUID, request: PaymentCreate, user: User) -> Invoice:
    invoice = db.scalar(
        select(Invoice)
        .where(Invoice.id == invoice_id, Invoice.organization_id == user.organization_id)
        .with_for_update()
    )
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    if invoice.status != InvoiceStatus.draft:
        raise HTTPException(409, "Only draft invoices can receive payments")
    paid = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.invoice_id == invoice.id))
    if Decimal(paid) + request.amount > invoice.total:
        raise HTTPException(422, "Payment exceeds outstanding balance")
    invoice.payments.append(
        Payment(amount=money(request.amount), method=request.method, reference=request.reference)
    )
    new_total = Decimal(paid) + request.amount
    if new_total == invoice.total:
        _complete_invoice(db, invoice)
    db.flush()
    return invoice


def _complete_invoice(db: Session, invoice: Invoice) -> None:
    for line in invoice.items:
        if line.item_type != "product" or not line.reference_id:
            continue
        product = db.scalar(
            select(Product).where(Product.id == line.reference_id).with_for_update()
        )
        if not product or product.stock_quantity < line.quantity:
            raise HTTPException(409, f"Insufficient stock for {line.description}")
        product.stock_quantity -= line.quantity
    customer = db.scalar(
        select(Customer).where(Customer.id == invoice.customer_id).with_for_update()
    )
    points = int(
        invoice.total * Decimal(str(settings.loyalty_points_per_currency))
    )
    customer.loyalty_points += points
    invoice.status = InvoiceStatus.paid
    invoice.paid_at = utcnow()
