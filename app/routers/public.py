from datetime import date, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.database import get_db
from app.models import ContactSubmission, ProductEnquiry, Review, ServiceCategory, ServiceItem, TimeSlot
from app.schemas import (
    BookingConfirmationPublic,
    BookingCreateRequest,
    ContactSubmissionCreate,
    EnquiryAckResponse,
    ProductEnquiryCreate,
    ReviewCreateRequest,
    ReviewPublic,
    ReviewSubmitAck,
    ReviewSummaryPublic,
    ServiceCategoryPublic,
    TimeSlotPublic,
)
from app.security import enforce_rate_limit
from app.services.booking_service import create_atomic_booking
from app.services.email_service import send_contact_notification, send_enquiry_notification

router = APIRouter(prefix="/api", tags=["Public API"])


@router.get("/health", summary="API health check")
def health_check(settings: Settings = Depends(get_settings)):
    return {
        "status": "ok",
        "service": settings.app_name,
        "business": settings.business_name,
    }


@router.get(
    "/services",
    response_model=List[ServiceCategoryPublic],
    dependencies=[Depends(enforce_rate_limit("read"))],
    summary="List active service categories and bookable services",
)
def list_services(db: Session = Depends(get_db)):
    categories = db.scalars(
        select(ServiceCategory)
        .where(ServiceCategory.is_active.is_(True))
        .options(selectinload(ServiceCategory.services))
        .order_by(ServiceCategory.display_order, ServiceCategory.id)
    ).all()

    result: List[ServiceCategoryPublic] = []
    for cat in categories:
        active_items = [item for item in cat.services if item.is_active]
        result.append(
            ServiceCategoryPublic(
                id=cat.id,
                name=cat.name,
                slug=cat.slug,
                description=cat.description,
                icon_name=cat.icon_name,
                display_order=cat.display_order,
                services=active_items,
            )
        )
    return result


@router.get(
    "/slots",
    response_model=List[TimeSlotPublic],
    dependencies=[Depends(enforce_rate_limit("read"))],
    summary="List public availability for a selected date (no customer data exposed)",
)
def list_slots(
    slot_date: Optional[date] = Query(default=None, alias="date", description="YYYY-MM-DD"),
    db: Session = Depends(get_db),
):
    target_date = slot_date or date.today()
    if target_date < date.today():
        return []
    if target_date > date.today() + timedelta(days=60):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Appointments can be viewed up to 60 days in advance.",
        )

    slots = db.scalars(
        select(TimeSlot)
        .where(TimeSlot.slot_date == target_date)
        .order_by(TimeSlot.start_time)
    ).all()

    return [
        TimeSlotPublic(
            id=slot.id,
            slot_date=slot.slot_date,
            start_time=slot.start_time,
            end_time=slot.end_time,
            is_available=(not slot.is_blocked) and (slot.booked_count < slot.capacity),
            remaining_spots=0 if slot.is_blocked else max(0, slot.capacity - slot.booked_count),
        )
        for slot in slots
    ]


@router.post(
    "/bookings",
    response_model=BookingConfirmationPublic,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit("write"))],
    summary="Book a service appointment atomically",
)
def create_booking(
    payload: BookingCreateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if payload.honeypot:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid submission.")
    return create_atomic_booking(db=db, payload=payload, settings=settings)


@router.post(
    "/enquiries",
    response_model=EnquiryAckResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit("write"))],
    summary="Submit a product sales enquiry",
)
def submit_product_enquiry(
    payload: ProductEnquiryCreate,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if payload.honeypot:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid submission.")

    enquiry = ProductEnquiry(
        product_name=payload.product_name,
        category=payload.category,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        customer_email=str(payload.customer_email) if payload.customer_email else None,
        quantity=payload.quantity,
        message=payload.message,
        status="new",
    )
    db.add(enquiry)
    db.commit()
    db.refresh(enquiry)

    owner_sent = send_enquiry_notification(settings, enquiry)
    if owner_sent:
        enquiry.owner_email_sent = True
        db.commit()

    return EnquiryAckResponse(
        id=enquiry.id,
        status=enquiry.status,
        owner_email_sent=owner_sent,
        message="Thank you! Your product enquiry has been received. V. Naresh will contact you shortly.",
    )


@router.post(
    "/contact",
    response_model=EnquiryAckResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit("write"))],
    summary="Submit a general contact form message",
)
def submit_contact_message(
    payload: ContactSubmissionCreate,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if payload.honeypot:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid submission.")

    submission = ContactSubmission(
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        customer_email=str(payload.customer_email) if payload.customer_email else None,
        subject=payload.subject,
        message=payload.message,
        status="new",
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)

    owner_sent = send_contact_notification(settings, submission)
    if owner_sent:
        submission.owner_email_sent = True
        db.commit()

    return EnquiryAckResponse(
        id=submission.id,
        status=submission.status,
        owner_email_sent=owner_sent,
        message="Thank you for contacting VN Tech Solutions! We will respond soon.",
    )


@router.get(
    "/reviews",
    response_model=ReviewSummaryPublic,
    dependencies=[Depends(enforce_rate_limit("read"))],
    summary="List approved customer reviews only",
)
def list_approved_reviews(db: Session = Depends(get_db)):
    reviews = db.scalars(
        select(Review)
        .where(Review.status == "approved")
        .order_by(Review.created_at.desc(), Review.id.desc())
    ).all()

    total = len(reviews)
    avg = round(sum(r.rating for r in reviews) / total, 1) if total > 0 else 0.0
    return ReviewSummaryPublic(
        average_rating=avg,
        total_approved=total,
        reviews=[ReviewPublic.model_validate(r) for r in reviews],
    )


@router.post(
    "/reviews",
    response_model=ReviewSubmitAck,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit("write"))],
    summary="Submit a customer rating and review (queued for moderation)",
)
def submit_review(
    payload: ReviewCreateRequest,
    db: Session = Depends(get_db),
):
    if payload.honeypot:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid submission.")

    review = Review(
        customer_name=payload.customer_name,
        customer_email=str(payload.customer_email) if payload.customer_email else None,
        service_type=payload.service_type,
        rating=payload.rating,
        comment=payload.comment,
        status="pending",
    )
    db.add(review)
    db.commit()
    db.refresh(review)

    return ReviewSubmitAck(
        id=review.id,
        status=review.status,
        message="Thank you for your feedback! Your review has been submitted for moderation before publishing.",
    )
