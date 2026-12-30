from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.database import get_db
from app.models import (
    Booking,
    ContactSubmission,
    ProductEnquiry,
    Review,
    ServiceCategory,
    ServiceItem,
    TimeSlot,
)
from app.schemas import (
    AdminBookingOut,
    AdminBookingStatusUpdate,
    AdminContactOut,
    AdminDashboardStats,
    AdminEnquiryOut,
    AdminEnquiryStatusUpdate,
    AdminLoginRequest,
    AdminReviewModeration,
    AdminReviewOut,
    AdminServiceUpdate,
    AdminSlotBulkGenerate,
    AdminSlotCreate,
    AdminSlotOut,
    AdminSlotUpdate,
    AdminTokenResponse,
    ServiceCategoryPublic,
    ServiceItemPublic,
)
from app.security import (
    create_admin_token,
    enforce_rate_limit,
    require_admin,
    verify_admin_credentials,
)

router = APIRouter(prefix="/api/admin", tags=["Admin API (Protected)"])

DEFAULT_DAILY_WINDOWS = [
    ("09:30", "10:30"),
    ("10:30", "11:30"),
    ("11:30", "12:30"),
    ("12:30", "13:30"),
    ("14:30", "15:30"),
    ("15:30", "16:30"),
    ("16:30", "17:30"),
    ("17:30", "18:30"),
]


@router.post(
    "/auth/login",
    response_model=AdminTokenResponse,
    dependencies=[Depends(enforce_rate_limit("admin_login", max_override=10))],
    summary="Authenticate proprietor/admin to obtain a Bearer token",
)
def admin_login(payload: AdminLoginRequest, settings: Settings = Depends(get_settings)):
    if not verify_admin_credentials(payload.username, payload.password, settings):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    token = create_admin_token(payload.username.strip(), settings)
    return AdminTokenResponse(
        access_token=token,
        expires_in_minutes=settings.admin_token_expire_minutes,
        username=payload.username.strip(),
    )


@router.get("/stats", response_model=AdminDashboardStats)
def get_dashboard_stats(
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    today = date.today()
    total_bookings = db.scalar(select(func.count(Booking.id))) or 0
    confirmed_bookings = (
        db.scalar(select(func.count(Booking.id)).where(Booking.status == "confirmed")) or 0
    )
    today_bookings = (
        db.scalar(
            select(func.count(Booking.id))
            .join(TimeSlot, Booking.time_slot_id == TimeSlot.id)
            .where(TimeSlot.slot_date == today)
        )
        or 0
    )
    pending_reviews = db.scalar(select(func.count(Review.id)).where(Review.status == "pending")) or 0
    approved_reviews = db.scalar(select(func.count(Review.id)).where(Review.status == "approved")) or 0
    new_enquiries = (
        db.scalar(select(func.count(ProductEnquiry.id)).where(ProductEnquiry.status == "new")) or 0
    )
    new_contacts = (
        db.scalar(select(func.count(ContactSubmission.id)).where(ContactSubmission.status == "new"))
        or 0
    )
    active_slots_upcoming = (
        db.scalar(
            select(func.count(TimeSlot.id)).where(
                TimeSlot.slot_date >= today,
                TimeSlot.is_blocked.is_(False),
                TimeSlot.booked_count < TimeSlot.capacity,
            )
        )
        or 0
    )
    return AdminDashboardStats(
        total_bookings=total_bookings,
        confirmed_bookings=confirmed_bookings,
        today_bookings=today_bookings,
        pending_reviews=pending_reviews,
        approved_reviews=approved_reviews,
        new_enquiries=new_enquiries,
        new_contacts=new_contacts,
        active_slots_upcoming=active_slots_upcoming,
    )


@router.get("/bookings", response_model=List[AdminBookingOut])
def list_bookings(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    slot_date: Optional[date] = Query(default=None, alias="date"),
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Booking)
        .options(selectinload(Booking.service), selectinload(Booking.time_slot))
        .order_by(Booking.created_at.desc(), Booking.id.desc())
    )
    if status_filter:
        stmt = stmt.where(Booking.status == status_filter)
    if slot_date:
        stmt = stmt.join(TimeSlot, Booking.time_slot_id == TimeSlot.id).where(TimeSlot.slot_date == slot_date)

    bookings = db.scalars(stmt).all()
    return [
        AdminBookingOut(
            id=b.id,
            booking_reference=b.booking_reference,
            service_id=b.service_id,
            service_name=b.service.name,
            time_slot_id=b.time_slot_id,
            slot_date=b.time_slot.slot_date,
            start_time=b.time_slot.start_time,
            end_time=b.time_slot.end_time,
            customer_name=b.customer_name,
            customer_phone=b.customer_phone,
            customer_email=b.customer_email,
            customer_address=b.customer_address,
            device_details=b.device_details,
            issue_description=b.issue_description,
            preferred_mode=b.preferred_mode,
            status=b.status,
            customer_email_sent=b.customer_email_sent,
            owner_email_sent=b.owner_email_sent,
            created_at=b.created_at,
        )
        for b in bookings
    ]


@router.patch("/bookings/{booking_id}/status", response_model=AdminBookingOut)
def update_booking_status(
    booking_id: int,
    payload: AdminBookingStatusUpdate,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    booking = db.scalar(
        select(Booking)
        .where(Booking.id == booking_id)
        .options(selectinload(Booking.service), selectinload(Booking.time_slot))
    )
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found.")

    previous_status = booking.status
    new_status = payload.status

    if previous_status != "cancelled" and new_status == "cancelled":
        db.execute(
            update(TimeSlot)
            .where(TimeSlot.id == booking.time_slot_id, TimeSlot.booked_count > 0)
            .values(booked_count=TimeSlot.booked_count - 1)
        )
    elif previous_status == "cancelled" and new_status != "cancelled":
        reserve = db.execute(
            update(TimeSlot)
            .where(
                TimeSlot.id == booking.time_slot_id,
                TimeSlot.is_blocked.is_(False),
                TimeSlot.booked_count < TimeSlot.capacity,
            )
            .values(booked_count=TimeSlot.booked_count + 1)
        )
        if reserve.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot reinstate booking because the slot is now full or blocked.",
            )

    booking.status = new_status
    db.commit()
    db.refresh(booking)

    return AdminBookingOut(
        id=booking.id,
        booking_reference=booking.booking_reference,
        service_id=booking.service_id,
        service_name=booking.service.name,
        time_slot_id=booking.time_slot_id,
        slot_date=booking.time_slot.slot_date,
        start_time=booking.time_slot.start_time,
        end_time=booking.time_slot.end_time,
        customer_name=booking.customer_name,
        customer_phone=booking.customer_phone,
        customer_email=booking.customer_email,
        customer_address=booking.customer_address,
        device_details=booking.device_details,
        issue_description=booking.issue_description,
        preferred_mode=booking.preferred_mode,
        status=booking.status,
        customer_email_sent=booking.customer_email_sent,
        owner_email_sent=booking.owner_email_sent,
        created_at=booking.created_at,
    )


@router.get("/slots", response_model=List[AdminSlotOut])
def list_admin_slots(
    slot_date: Optional[date] = Query(default=None, alias="date"),
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(TimeSlot).order_by(TimeSlot.slot_date, TimeSlot.start_time)
    if slot_date:
        stmt = stmt.where(TimeSlot.slot_date == slot_date)
    else:
        stmt = stmt.where(TimeSlot.slot_date >= date.today())
    return db.scalars(stmt).all()


@router.post("/slots", response_model=AdminSlotOut, status_code=status.HTTP_201_CREATED)
def create_slot(
    payload: AdminSlotCreate,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if payload.end_time <= payload.start_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End time must be after start time.",
        )
    existing = db.scalar(
        select(TimeSlot).where(
            TimeSlot.slot_date == payload.slot_date,
            TimeSlot.start_time == payload.start_time,
        )
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A slot already exists for that date and start time.",
        )
    slot = TimeSlot(**payload.model_dump())
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return slot


@router.post("/slots/bulk-generate")
def bulk_generate_slots(
    payload: AdminSlotBulkGenerate,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    created = 0
    for offset in range(payload.days):
        target_day = payload.start_date + timedelta(days=offset)
        if not payload.include_sundays and target_day.weekday() == 6:
            continue
        for start_time, end_time in DEFAULT_DAILY_WINDOWS:
            exists = db.scalar(
                select(TimeSlot.id).where(
                    TimeSlot.slot_date == target_day,
                    TimeSlot.start_time == start_time,
                )
            )
            if not exists:
                db.add(
                    TimeSlot(
                        slot_date=target_day,
                        start_time=start_time,
                        end_time=end_time,
                        capacity=payload.capacity,
                        is_blocked=False,
                    )
                )
                created += 1
    db.commit()
    return {"created_slots": created}


@router.patch("/slots/{slot_id}", response_model=AdminSlotOut)
def update_slot(
    slot_id: int,
    payload: AdminSlotUpdate,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    slot = db.scalar(select(TimeSlot).where(TimeSlot.id == slot_id))
    if not slot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Time slot not found.")

    if payload.capacity is not None:
        if payload.capacity < slot.booked_count:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Capacity cannot be lower than current booked count ({slot.booked_count}).",
            )
        slot.capacity = payload.capacity
    if payload.is_blocked is not None:
        slot.is_blocked = payload.is_blocked
    if payload.notes is not None:
        slot.notes = payload.notes

    db.commit()
    db.refresh(slot)
    return slot


@router.get("/reviews", response_model=List[AdminReviewOut])
def list_all_reviews(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(Review).order_by(Review.created_at.desc(), Review.id.desc())
    if status_filter:
        stmt = stmt.where(Review.status == status_filter)
    return db.scalars(stmt).all()


@router.patch("/reviews/{review_id}", response_model=AdminReviewOut)
def moderate_review(
    review_id: int,
    payload: AdminReviewModeration,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    review = db.scalar(select(Review).where(Review.id == review_id))
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")

    review.status = payload.status
    if payload.moderator_note is not None:
        review.moderator_note = payload.moderator_note
    review.moderated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(review)
    return review


@router.delete("/reviews/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_review(
    review_id: int,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    review = db.scalar(select(Review).where(Review.id == review_id))
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")
    db.delete(review)
    db.commit()


@router.get("/enquiries", response_model=List[AdminEnquiryOut])
def list_enquiries(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(ProductEnquiry).order_by(ProductEnquiry.created_at.desc(), ProductEnquiry.id.desc())
    if status_filter:
        stmt = stmt.where(ProductEnquiry.status == status_filter)
    return db.scalars(stmt).all()


@router.patch("/enquiries/{enquiry_id}/status", response_model=AdminEnquiryOut)
def update_enquiry_status(
    enquiry_id: int,
    payload: AdminEnquiryStatusUpdate,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    enquiry = db.scalar(select(ProductEnquiry).where(ProductEnquiry.id == enquiry_id))
    if not enquiry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enquiry not found.")
    enquiry.status = payload.status
    db.commit()
    db.refresh(enquiry)
    return enquiry


@router.get("/contacts", response_model=List[AdminContactOut])
def list_contacts(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(ContactSubmission).order_by(
        ContactSubmission.created_at.desc(), ContactSubmission.id.desc()
    )
    if status_filter:
        stmt = stmt.where(ContactSubmission.status == status_filter)
    return db.scalars(stmt).all()


@router.patch("/contacts/{contact_id}/status", response_model=AdminContactOut)
def update_contact_status(
    contact_id: int,
    payload: AdminEnquiryStatusUpdate,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    contact = db.scalar(select(ContactSubmission).where(ContactSubmission.id == contact_id))
    if not contact:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact submission not found.")
    contact.status = payload.status
    db.commit()
    db.refresh(contact)
    return contact


@router.get("/services", response_model=List[ServiceCategoryPublic])
def list_all_services_admin(
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(ServiceCategory)
        .options(selectinload(ServiceCategory.services))
        .order_by(ServiceCategory.display_order, ServiceCategory.id)
    ).all()


@router.patch("/services/{service_id}", response_model=ServiceItemPublic)
def update_service_item(
    service_id: int,
    payload: AdminServiceUpdate,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    item = db.scalar(select(ServiceItem).where(ServiceItem.id == service_id))
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service item not found.")

    for field_name, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field_name, value)
    db.commit()
    db.refresh(item)
    return item
