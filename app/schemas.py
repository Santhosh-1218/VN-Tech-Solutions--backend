import re
from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

PHONE_PATTERN = re.compile(r"^(?:\+?91[\s-]?)?[6-9]\d{9}$")
TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def clean_text(value: str) -> str:
    """Collapse excess whitespace and strip control characters."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value).strip()
    return re.sub(r"\s+", " ", cleaned)


def normalize_indian_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value.strip())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("Please enter a valid 10-digit Indian mobile number.")
    return digits


class ServiceItemPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    name: str
    slug: str
    short_description: str
    estimated_duration: str
    starting_price_label: str
    service_mode: str
    is_active: bool


class ServiceCategoryPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    description: str
    icon_name: str
    display_order: int
    services: List[ServiceItemPublic] = []


class TimeSlotPublic(BaseModel):
    """Public time slot view exposing availability only (never customer PII)."""

    id: int
    slot_date: date
    start_time: str
    end_time: str
    is_available: bool
    remaining_spots: int


class BookingCreateRequest(BaseModel):
    service_id: int = Field(gt=0)
    time_slot_id: int = Field(gt=0)
    customer_name: str = Field(min_length=2, max_length=120)
    customer_phone: str = Field(min_length=10, max_length=20)
    customer_email: EmailStr
    customer_address: Optional[str] = Field(default=None, max_length=500)
    device_details: Optional[str] = Field(default=None, max_length=250)
    issue_description: Optional[str] = Field(default=None, max_length=1500)
    preferred_mode: Literal["Workshop Visit", "Onsite Visit"] = "Workshop Visit"
    honeypot: Optional[str] = Field(default=None, max_length=100)

    @field_validator("customer_name")
    @classmethod
    def validate_required_text(cls, v: str) -> str:
        cleaned = clean_text(v)
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned

    @field_validator("customer_address", "device_details", "issue_description")
    @classmethod
    def validate_optional_text(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = clean_text(v)
        return cleaned or None

    @field_validator("customer_phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return normalize_indian_phone(v)


class BookingConfirmationPublic(BaseModel):
    """Safe confirmation returned exclusively to the submitting customer."""

    booking_reference: str
    service_name: str
    slot_date: date
    start_time: str
    end_time: str
    preferred_mode: str
    status: str
    customer_email_sent: bool
    owner_email_sent: bool
    message: str


class ProductEnquiryCreate(BaseModel):
    product_name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    customer_name: str = Field(min_length=2, max_length=120)
    customer_phone: str = Field(min_length=10, max_length=20)
    customer_email: Optional[EmailStr] = None
    quantity: int = Field(default=1, ge=1, le=500)
    message: str = Field(min_length=5, max_length=1500)
    honeypot: Optional[str] = Field(default=None, max_length=100)

    @field_validator("product_name", "category", "customer_name", "message")
    @classmethod
    def validate_text(cls, v: str) -> str:
        cleaned = clean_text(v)
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned

    @field_validator("customer_phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return normalize_indian_phone(v)


class EnquiryAckResponse(BaseModel):
    id: int
    status: str
    owner_email_sent: bool
    message: str


class ContactSubmissionCreate(BaseModel):
    customer_name: str = Field(min_length=2, max_length=120)
    customer_phone: str = Field(min_length=10, max_length=20)
    customer_email: Optional[EmailStr] = None
    subject: str = Field(min_length=3, max_length=180)
    message: str = Field(min_length=5, max_length=2000)
    honeypot: Optional[str] = Field(default=None, max_length=100)

    @field_validator("customer_name", "subject", "message")
    @classmethod
    def validate_text(cls, v: str) -> str:
        cleaned = clean_text(v)
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned

    @field_validator("customer_phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return normalize_indian_phone(v)


class ReviewCreateRequest(BaseModel):
    customer_name: str = Field(min_length=2, max_length=120)
    customer_email: Optional[EmailStr] = None
    service_type: str = Field(min_length=2, max_length=120)
    rating: int = Field(ge=1, le=5)
    comment: str = Field(min_length=10, max_length=1500)
    honeypot: Optional[str] = Field(default=None, max_length=100)

    @field_validator("customer_name", "service_type", "comment")
    @classmethod
    def validate_text(cls, v: str) -> str:
        cleaned = clean_text(v)
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned


class ReviewPublic(BaseModel):
    """Approved customer review for public display (excludes email/moderation fields)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_name: str
    service_type: str
    rating: int
    comment: str
    created_at: datetime


class ReviewSummaryPublic(BaseModel):
    average_rating: float
    total_approved: int
    reviews: List[ReviewPublic]


class ReviewSubmitAck(BaseModel):
    id: int
    status: str
    message: str


# -------------------- Secured Admin Schemas --------------------


class AdminLoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class AdminTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    username: str


class AdminDashboardStats(BaseModel):
    total_bookings: int
    confirmed_bookings: int
    today_bookings: int
    pending_reviews: int
    approved_reviews: int
    new_enquiries: int
    new_contacts: int
    active_slots_upcoming: int


class AdminBookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    booking_reference: str
    service_id: int
    service_name: str
    time_slot_id: int
    slot_date: date
    start_time: str
    end_time: str
    customer_name: str
    customer_phone: str
    customer_email: str
    customer_address: str
    device_details: Optional[str]
    issue_description: str
    preferred_mode: str
    status: str
    customer_email_sent: bool
    owner_email_sent: bool
    created_at: datetime


class AdminBookingStatusUpdate(BaseModel):
    status: Literal["confirmed", "in_progress", "completed", "cancelled"]


class AdminSlotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slot_date: date
    start_time: str
    end_time: str
    capacity: int
    booked_count: int
    is_blocked: bool
    notes: Optional[str]


class AdminSlotCreate(BaseModel):
    slot_date: date
    start_time: str = Field(pattern=TIME_PATTERN.pattern)
    end_time: str = Field(pattern=TIME_PATTERN.pattern)
    capacity: int = Field(default=1, ge=1, le=20)
    is_blocked: bool = False
    notes: Optional[str] = Field(default=None, max_length=200)


class AdminSlotBulkGenerate(BaseModel):
    start_date: date
    days: int = Field(default=7, ge=1, le=60)
    capacity: int = Field(default=1, ge=1, le=10)
    include_sundays: bool = False


class AdminSlotUpdate(BaseModel):
    is_blocked: Optional[bool] = None
    capacity: Optional[int] = Field(default=None, ge=1, le=20)
    notes: Optional[str] = Field(default=None, max_length=200)


class AdminReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_name: str
    customer_email: Optional[str]
    service_type: str
    rating: int
    comment: str
    status: str
    moderator_note: Optional[str]
    created_at: datetime
    moderated_at: Optional[datetime]


class AdminReviewModeration(BaseModel):
    status: Literal["approved", "rejected", "pending"]
    moderator_note: Optional[str] = Field(default=None, max_length=250)


class AdminEnquiryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_name: str
    category: str
    customer_name: str
    customer_phone: str
    customer_email: Optional[str]
    quantity: int
    message: str
    status: str
    owner_email_sent: bool
    created_at: datetime


class AdminContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_name: str
    customer_phone: str
    customer_email: Optional[str]
    subject: str
    message: str
    status: str
    owner_email_sent: bool
    created_at: datetime


class AdminEnquiryStatusUpdate(BaseModel):
    status: Literal["new", "contacted", "resolved"]


class AdminServiceUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    short_description: Optional[str] = Field(default=None, min_length=5, max_length=500)
    estimated_duration: Optional[str] = Field(default=None, min_length=2, max_length=60)
    starting_price_label: Optional[str] = Field(default=None, min_length=2, max_length=80)
    service_mode: Optional[str] = Field(default=None, min_length=2, max_length=60)
    is_active: Optional[bool] = None
