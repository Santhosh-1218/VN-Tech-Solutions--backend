from datetime import date, datetime, timezone
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ServiceCategory(Base):
    """Top-level service category (e.g. CCTV & Security, Laptops & Computers)."""

    __tablename__ = "service_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    icon_name: Mapped[str] = mapped_column(String(60), nullable=False, default="Wrench")
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    services: Mapped[List["ServiceItem"]] = relationship(
        "ServiceItem",
        back_populates="category",
        cascade="all, delete-orphan",
        order_by="ServiceItem.id",
    )


class ServiceItem(Base):
    """Specific bookable service offered by VN Tech Solutions."""

    __tablename__ = "service_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("service_categories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    short_description: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_duration: Mapped[str] = mapped_column(String(60), nullable=False, default="60 mins")
    starting_price_label: Mapped[str] = mapped_column(String(80), nullable=False, default="Inspection Quote")
    service_mode: Mapped[str] = mapped_column(String(60), nullable=False, default="Workshop & Onsite")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    category: Mapped["ServiceCategory"] = relationship("ServiceCategory", back_populates="services")
    bookings: Mapped[List["Booking"]] = relationship("Booking", back_populates="service")


class TimeSlot(Base):
    """Bookable appointment time slot with atomic capacity tracking."""

    __tablename__ = "time_slots"
    __table_args__ = (
        UniqueConstraint("slot_date", "start_time", name="uq_time_slot_date_start"),
        CheckConstraint("capacity >= 1", name="ck_slot_capacity_positive"),
        CheckConstraint("booked_count >= 0", name="ck_slot_booked_non_negative"),
        CheckConstraint("booked_count <= capacity", name="ck_slot_not_overbooked"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    slot_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    start_time: Mapped[str] = mapped_column(String(10), nullable=False)  # HH:MM (24h)
    end_time: Mapped[str] = mapped_column(String(10), nullable=False)    # HH:MM (24h)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    booked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    bookings: Mapped[List["Booking"]] = relationship("Booking", back_populates="time_slot")


class Booking(Base):
    """Confirmed customer service appointment."""

    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    booking_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    service_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("service_items.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    time_slot_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("time_slots.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    customer_email: Mapped[str] = mapped_column(String(160), nullable=False)
    customer_address: Mapped[str] = mapped_column(Text, nullable=False)
    device_details: Mapped[Optional[str]] = mapped_column(String(250), nullable=True)
    issue_description: Mapped[str] = mapped_column(Text, nullable=False)
    preferred_mode: Mapped[str] = mapped_column(String(40), nullable=False, default="Workshop Visit")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="confirmed", index=True)
    customer_email_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    owner_email_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    service: Mapped["ServiceItem"] = relationship("ServiceItem", back_populates="bookings")
    time_slot: Mapped["TimeSlot"] = relationship("TimeSlot", back_populates="bookings")


class ProductEnquiry(Base):
    """Customer sales enquiry for CCTV, laptops, computers, printers or accessories."""

    __tablename__ = "product_enquiries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    customer_email: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="new", index=True)
    owner_email_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ContactSubmission(Base):
    """General contact form submission."""

    __tablename__ = "contact_submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    customer_email: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    subject: Mapped[str] = mapped_column(String(180), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="new", index=True)
    owner_email_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Review(Base):
    """Customer ratings and reviews with strict moderation support."""

    __tablename__ = "reviews"
    __table_args__ = (CheckConstraint("rating >= 1 AND rating <= 5", name="ck_review_rating_range"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    customer_email: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    service_type: Mapped[str] = mapped_column(String(120), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    moderator_note: Mapped[Optional[str]] = mapped_column(String(250), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    moderated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
