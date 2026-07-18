import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.app.api.dependencies import get_current_user, require_roles
from backend.app.core.security import create_access_token, hash_password, verify_password
from backend.app.database import get_db
from backend.app.models import (
    Appointment,
    AppointmentStatus,
    AuditLog,
    Campaign,
    CampaignChannel,
    CampaignStatus,
    Customer,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    Organization,
    Product,
    Role,
    Service,
    User,
    utcnow,
)
from backend.app.schemas import (
    AppointmentCreate,
    AppointmentRead,
    AppointmentStatusUpdate,
    BootstrapRequest,
    CampaignCreate,
    CampaignRead,
    CustomerCreate,
    CustomerRead,
    ForecastPoint,
    InvoiceCreate,
    InvoiceRead,
    PaymentCreate,
    ProductCreate,
    ProductRead,
    Recommendation,
    ServiceCreate,
    ServiceRead,
    Token,
    UserCreate,
    UserRead,
)
from backend.app.services.analytics import linear_forecast
from backend.app.services.billing import add_payment, create_invoice
from backend.app.services.messaging import MetaWhatsAppProvider, TwilioSMSProvider

router = APIRouter()


def audit(db: Session, user: User, action: str, entity: object) -> None:
    db.add(
        AuditLog(
            organization_id=user.organization_id,
            user_id=user.id,
            action=action,
            entity_type=entity.__class__.__name__,
            entity_id=str(getattr(entity, "id", "")),
        )
    )


@router.post("/auth/bootstrap", response_model=Token, status_code=201)
def bootstrap(request: BootstrapRequest, db: Session = Depends(get_db)) -> Token:
    if db.scalar(select(func.count()).select_from(Organization)):
        raise HTTPException(409, "Bootstrap has already been completed")
    organization = Organization(
        name=request.salon_name, currency=request.currency.upper()
    )
    db.add(organization)
    db.flush()
    owner = User(
        organization_id=organization.id,
        email=request.email.lower(),
        full_name=request.owner_name,
        password_hash=hash_password(request.password),
        role=Role.owner,
    )
    db.add(owner)
    db.commit()
    return Token(
        access_token=create_access_token(owner.id, organization.id, owner.role.value),
        user_name=owner.full_name,
        role=owner.role,
    )


@router.post("/auth/token", response_model=Token)
def login(
    form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)
) -> Token:
    user = db.scalar(select(User).where(User.email == form.username.lower()))
    if not user or not user.active or not verify_password(form.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return Token(
        access_token=create_access_token(user.id, user.organization_id, user.role.value),
        user_name=user.full_name,
        role=user.role,
    )


@router.get("/auth/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.get("/users", response_model=list[UserRead])
def list_users(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(User.organization_id == user.organization_id)
            .order_by(User.full_name)
        )
    )


@router.post("/users", response_model=UserRead, status_code=201)
def add_user(
    request: UserCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.owner, Role.manager)),
) -> User:
    if user.role == Role.manager and request.role in (Role.owner, Role.manager):
        raise HTTPException(403, "Managers cannot create owners or managers")
    created = User(
        organization_id=user.organization_id,
        email=request.email.lower(),
        full_name=request.full_name,
        password_hash=hash_password(request.password),
        role=request.role,
    )
    db.add(created)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A user with this email already exists") from None
    db.refresh(created)
    return created


@router.get("/customers", response_model=list[CustomerRead])
def list_customers(
    search: str = "",
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Customer]:
    query = select(Customer).where(Customer.organization_id == user.organization_id)
    if search:
        query = query.where(
            or_(
                Customer.full_name.ilike(f"%{search}%"),
                Customer.phone.ilike(f"%{search}%"),
            )
        )
    return list(db.scalars(query.order_by(Customer.full_name).limit(limit)))


@router.post("/customers", response_model=CustomerRead, status_code=201)
def add_customer(
    request: CustomerCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Customer:
    customer = Customer(organization_id=user.organization_id, **request.model_dump())
    db.add(customer)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A customer with this phone number already exists") from None
    db.refresh(customer)
    return customer


@router.get("/services", response_model=list[ServiceRead])
def list_services(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[Service]:
    return list(
        db.scalars(
            select(Service)
            .where(Service.organization_id == user.organization_id, Service.active.is_(True))
            .order_by(Service.name)
        )
    )


@router.post("/services", response_model=ServiceRead, status_code=201)
def add_service(
    request: ServiceCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.owner, Role.manager)),
) -> Service:
    service = Service(organization_id=user.organization_id, **request.model_dump())
    db.add(service)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A service with this name already exists") from None
    db.refresh(service)
    return service


@router.get("/appointments", response_model=list[AppointmentRead])
def list_appointments(
    start: datetime | None = None,
    end: datetime | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Appointment]:
    start = start or datetime.now(timezone.utc).replace(hour=0, minute=0, second=0)
    end = end or start + timedelta(days=7)
    query = (
        select(Appointment)
        .options(
            selectinload(Appointment.customer),
            selectinload(Appointment.service),
            selectinload(Appointment.staff),
        )
        .where(
            Appointment.organization_id == user.organization_id,
            Appointment.starts_at < end,
            Appointment.ends_at > start,
        )
        .order_by(Appointment.starts_at)
    )
    return list(db.scalars(query))


@router.post("/appointments", response_model=AppointmentRead, status_code=201)
def add_appointment(
    request: AppointmentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Appointment:
    service = db.scalar(
        select(Service).where(
            Service.id == request.service_id,
            Service.organization_id == user.organization_id,
            Service.active.is_(True),
        )
    )
    staff = db.scalar(
        select(User).where(
            User.id == request.staff_id,
            User.organization_id == user.organization_id,
            User.active.is_(True),
        )
    )
    customer = db.scalar(
        select(Customer).where(
            Customer.id == request.customer_id,
            Customer.organization_id == user.organization_id,
        )
    )
    if not service or not staff or not customer:
        raise HTTPException(404, "Customer, service, or staff member not found")
    ends_at = request.starts_at + timedelta(minutes=service.duration_minutes)
    conflict = db.scalar(
        select(Appointment.id).where(
            Appointment.staff_id == staff.id,
            Appointment.status.not_in(
                [AppointmentStatus.cancelled, AppointmentStatus.no_show]
            ),
            Appointment.starts_at < ends_at,
            Appointment.ends_at > request.starts_at,
        )
    )
    if conflict:
        raise HTTPException(409, "Staff member already has an appointment in this time slot")
    appointment = Appointment(
        organization_id=user.organization_id,
        ends_at=ends_at,
        **request.model_dump(),
    )
    db.add(appointment)
    audit(db, user, "appointment.created", appointment)
    db.commit()
    return db.scalar(
        select(Appointment)
        .options(
            selectinload(Appointment.customer),
            selectinload(Appointment.service),
            selectinload(Appointment.staff),
        )
        .where(Appointment.id == appointment.id)
    )


@router.patch("/appointments/{appointment_id}/status", response_model=AppointmentRead)
def update_appointment_status(
    appointment_id: uuid.UUID,
    request: AppointmentStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Appointment:
    appointment = db.scalar(
        select(Appointment)
        .options(
            selectinload(Appointment.customer),
            selectinload(Appointment.service),
            selectinload(Appointment.staff),
        )
        .where(
            Appointment.id == appointment_id,
            Appointment.organization_id == user.organization_id,
        )
    )
    if not appointment:
        raise HTTPException(404, "Appointment not found")
    appointment.status = request.status
    audit(db, user, "appointment.status_changed", appointment)
    db.commit()
    return appointment


@router.get("/products", response_model=list[ProductRead])
def list_products(
    low_stock: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Product]:
    query = select(Product).where(
        Product.organization_id == user.organization_id, Product.active.is_(True)
    )
    if low_stock:
        query = query.where(Product.stock_quantity <= Product.reorder_level)
    return list(db.scalars(query.order_by(Product.name)))


@router.post("/products", response_model=ProductRead, status_code=201)
def add_product(
    request: ProductCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.owner, Role.manager)),
) -> Product:
    product = Product(organization_id=user.organization_id, **request.model_dump())
    db.add(product)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A product with this SKU already exists") from None
    db.refresh(product)
    return product


@router.post("/invoices", response_model=InvoiceRead, status_code=201)
def add_invoice(
    request: InvoiceCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.owner, Role.manager, Role.receptionist)),
) -> Invoice:
    invoice = create_invoice(db, request, user)
    audit(db, user, "invoice.created", invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


@router.get("/invoices", response_model=list[InvoiceRead])
def list_invoices(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Invoice]:
    return list(
        db.scalars(
            select(Invoice)
            .options(selectinload(Invoice.items))
            .where(Invoice.organization_id == user.organization_id)
            .order_by(Invoice.created_at.desc())
            .limit(limit)
        )
    )


@router.post("/invoices/{invoice_id}/payments", response_model=InvoiceRead)
def pay_invoice(
    invoice_id: uuid.UUID,
    request: PaymentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.owner, Role.manager, Role.receptionist)),
) -> Invoice:
    invoice = add_payment(db, invoice_id, request, user)
    audit(db, user, "invoice.payment_received", invoice)
    db.commit()
    return invoice


@router.post("/campaigns", response_model=CampaignRead, status_code=201)
def add_campaign(
    request: CampaignCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.owner, Role.manager)),
) -> Campaign:
    campaign = Campaign(organization_id=user.organization_id, **request.model_dump())
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return campaign


@router.post("/campaigns/{campaign_id}/send", response_model=CampaignRead)
def send_campaign(
    campaign_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.owner, Role.manager)),
) -> Campaign:
    campaign = db.scalar(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.organization_id == user.organization_id,
        )
    )
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    if campaign.status != CampaignStatus.draft:
        raise HTTPException(409, "Campaign has already been processed")
    recipients = list(
        db.scalars(
            select(Customer).where(
                Customer.organization_id == user.organization_id,
                Customer.marketing_consent.is_(True),
            )
        )
    )
    provider = (
        TwilioSMSProvider()
        if campaign.channel == CampaignChannel.sms
        else MetaWhatsAppProvider()
    )
    try:
        for recipient in recipients:
            provider.send(recipient.phone, campaign.message)
    except (RuntimeError, httpx.HTTPError) as exc:
        campaign.status = CampaignStatus.failed
        db.commit()
        raise HTTPException(502, str(exc)) from exc
    campaign.status = CampaignStatus.sent
    campaign.recipient_count = len(recipients)
    campaign.sent_at = utcnow()
    audit(db, user, "campaign.sent", campaign)
    db.commit()
    return campaign


@router.get("/analytics/sales-forecast", response_model=list[ForecastPoint])
def sales_forecast(
    periods: int = Query(default=3, ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.owner, Role.manager)),
) -> list[ForecastPoint]:
    since = datetime.now(timezone.utc) - timedelta(days=365)
    invoices = db.execute(
        select(Invoice.paid_at, Invoice.total).where(
            Invoice.organization_id == user.organization_id,
            Invoice.status == InvoiceStatus.paid,
            Invoice.paid_at >= since,
        )
    ).all()
    monthly: dict[date, Decimal] = defaultdict(lambda: Decimal("0"))
    for paid_at, total in invoices:
        monthly[date(paid_at.year, paid_at.month, 1)] += total
    forecast = linear_forecast(sorted(monthly.items()), periods)
    return [ForecastPoint(period=period, forecast_sales=value) for period, value in forecast]


@router.get(
    "/analytics/customers/{customer_id}/recommendations",
    response_model=list[Recommendation],
)
def product_recommendations(
    customer_id: uuid.UUID,
    limit: int = Query(default=3, ge=1, le=10),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Recommendation]:
    customer = db.scalar(
        select(Customer.id).where(
            Customer.id == customer_id,
            Customer.organization_id == user.organization_id,
        )
    )
    if not customer:
        raise HTTPException(404, "Customer not found")
    popular = db.execute(
        select(Product, func.coalesce(func.sum(InvoiceItem.quantity), 0).label("sales"))
        .outerjoin(
            InvoiceItem,
            (InvoiceItem.reference_id == Product.id)
            & (InvoiceItem.item_type == "product"),
        )
        .where(
            Product.organization_id == user.organization_id,
            Product.active.is_(True),
            Product.stock_quantity > 0,
        )
        .group_by(Product.id)
        .order_by(func.coalesce(func.sum(InvoiceItem.quantity), 0).desc(), Product.name)
        .limit(limit)
    ).all()
    maximum = max((row.sales for row in popular), default=1) or 1
    return [
        Recommendation(
            product_id=row.Product.id,
            product_name=row.Product.name,
            score=float(row.sales / maximum),
            reason="Popular with salon customers and currently in stock",
        )
        for row in popular
    ]


@router.get("/dashboard")
def dashboard(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    appointments = db.scalar(
        select(func.count()).select_from(Appointment).where(
            Appointment.organization_id == user.organization_id,
            Appointment.starts_at >= today,
            Appointment.starts_at < today + timedelta(days=1),
        )
    )
    sales = db.scalar(
        select(func.coalesce(func.sum(Invoice.total), 0)).where(
            Invoice.organization_id == user.organization_id,
            Invoice.status == InvoiceStatus.paid,
            Invoice.paid_at >= today,
        )
    )
    low_stock = db.scalar(
        select(func.count()).select_from(Product).where(
            Product.organization_id == user.organization_id,
            Product.active.is_(True),
            Product.stock_quantity <= Product.reorder_level,
        )
    )
    return {
        "appointments_today": appointments,
        "sales_today": str(sales),
        "low_stock_products": low_stock,
    }
