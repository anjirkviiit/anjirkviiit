import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from backend.app.models import (
    AppointmentStatus,
    CampaignChannel,
    CampaignStatus,
    InvoiceStatus,
    PaymentMethod,
    Role,
)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_name: str
    role: Role


class BootstrapRequest(BaseModel):
    salon_name: str = Field(min_length=2, max_length=160)
    owner_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    currency: str = Field(default="USD", min_length=3, max_length=3)


class UserRead(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: Role
    active: bool


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=10, max_length=128)
    role: Role


class CustomerCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=7, max_length=32)
    email: EmailStr | None = None
    birth_date: date | None = None
    notes: str | None = None
    marketing_consent: bool = False


class CustomerRead(CustomerCreate, ORMModel):
    id: uuid.UUID
    loyalty_points: int
    created_at: datetime


class ServiceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    duration_minutes: int = Field(gt=0, le=1440)
    price: Decimal = Field(ge=0, decimal_places=2)


class ServiceRead(ServiceCreate, ORMModel):
    id: uuid.UUID
    active: bool


class AppointmentCreate(BaseModel):
    customer_id: uuid.UUID
    service_id: uuid.UUID
    staff_id: uuid.UUID
    starts_at: datetime
    notes: str | None = None


class AppointmentRead(ORMModel):
    id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    status: AppointmentStatus
    notes: str | None
    customer: CustomerRead
    service: ServiceRead
    staff: UserRead


class AppointmentStatusUpdate(BaseModel):
    status: AppointmentStatus


class ProductCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=2, max_length=160)
    retail_price: Decimal = Field(ge=0)
    cost_price: Decimal = Field(default=Decimal("0"), ge=0)
    stock_quantity: int = Field(default=0, ge=0)
    reorder_level: int = Field(default=5, ge=0)


class ProductRead(ProductCreate, ORMModel):
    id: uuid.UUID
    active: bool


class InvoiceItemCreate(BaseModel):
    item_type: str = Field(pattern="^(service|product)$")
    reference_id: uuid.UUID
    quantity: int = Field(default=1, gt=0, le=1000)


class InvoiceCreate(BaseModel):
    customer_id: uuid.UUID
    items: list[InvoiceItemCreate] = Field(min_length=1)
    tax_rate: Decimal = Field(default=Decimal("0"), ge=0, le=1)
    discount: Decimal = Field(default=Decimal("0"), ge=0)
    loyalty_points_to_redeem: int = Field(default=0, ge=0)


class InvoiceItemRead(ORMModel):
    item_type: str
    reference_id: uuid.UUID | None
    description: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class InvoiceRead(ORMModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    status: InvoiceStatus
    subtotal: Decimal
    tax: Decimal
    discount: Decimal
    total: Decimal
    loyalty_points_redeemed: int
    paid_at: datetime | None
    created_at: datetime
    items: list[InvoiceItemRead]


class PaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0)
    method: PaymentMethod
    reference: str | None = None


class CampaignCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    channel: CampaignChannel
    message: str = Field(min_length=1, max_length=1600)


class CampaignRead(CampaignCreate, ORMModel):
    id: uuid.UUID
    status: CampaignStatus
    recipient_count: int
    sent_at: datetime | None


class ForecastPoint(BaseModel):
    period: str
    forecast_sales: Decimal


class Recommendation(BaseModel):
    product_id: uuid.UUID
    product_name: str
    score: float
    reason: str


class DateRange(BaseModel):
    start: datetime
    end: datetime

    @model_validator(mode="after")
    def end_after_start(self) -> "DateRange":
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self
