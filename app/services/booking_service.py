import secrets
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Booking, ServiceItem, TimeSlot
from app.schemas import BookingConfirmationPublic, BookingCreateRequest
from app.services.email_service import send_booking_notifications


def generate_booking_reference(slot_date: date) -> str:
    """Generate a readable unique booking reference like VNT-20261230-A4F9C2."""
    suffix = secrets.token_hex(3).upper()
    return f"VNT-{slot_date.strftime('%Y%m%d')}-{suffix}"


def create_atomic_booking(
    db: Session,
    payload: BookingCreateRequest,
    settings: Settings,
) -> BookingConfirmationPublic:
    """
    Create a booking using an atomic conditional UPDATE on TimeSlot to prevent double-booking
    under concurrent requests across both SQLite and PostgreSQL.
    """
    service = db.scalar(
        select(ServiceItem).where(ServiceItem.id == payload.service_id, ServiceItem.is_active.is_(True))
    )
    if not service:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected service is not available.",
        )

    slot = db.scalar(select(TimeSlot).where(TimeSlot.id == payload.time_slot_id))
    if not slot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected time slot does not exist.",
        )

    if slot.slot_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot book an appointment in the past.",
        )

    if payload.preferred_mode == "Onsite Visit" and (
        not payload.customer_address or len(payload.customer_address.strip()) < 4
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please enter your address or locality for an Onsite Visit.",
        )

    resolved_address = payload.customer_address or "Workshop Visit (Penamaluru Center)"
    resolved_issue = payload.issue_description or "Standard service & inspection request"

    # Atomic conditional reservation: succeeds only if slot is unblocked and has capacity left.
    reserve_stmt = (
        update(TimeSlot)
        .where(
            TimeSlot.id == payload.time_slot_id,
            TimeSlot.is_blocked.is_(False),
            TimeSlot.booked_count < TimeSlot.capacity,
        )
        .values(booked_count=TimeSlot.booked_count + 1)
    )

    try:
        result = db.execute(reserve_stmt)
        if result.rowcount == 0:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This time slot is no longer available. Please choose another available slot.",
            )

        booking_ref = generate_booking_reference(slot.slot_date)
        while db.scalar(select(Booking.id).where(Booking.booking_reference == booking_ref)):
            booking_ref = generate_booking_reference(slot.slot_date)

        booking = Booking(
            booking_reference=booking_ref,
            service_id=service.id,
            time_slot_id=slot.id,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            customer_email=str(payload.customer_email),
            customer_address=resolved_address,
            device_details=payload.device_details,
            issue_description=resolved_issue,
            preferred_mode=payload.preferred_mode,
            status="confirmed",
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)
    except HTTPException:
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This time slot could not be reserved due to a concurrent update. Please try again.",
        ) from exc
    except Exception:
        db.rollback()
        raise

    customer_sent, owner_sent = send_booking_notifications(settings, booking, service, slot)
    if customer_sent or owner_sent:
        booking.customer_email_sent = customer_sent
        booking.owner_email_sent = owner_sent
        db.commit()

    return BookingConfirmationPublic(
        booking_reference=booking.booking_reference,
        service_name=service.name,
        slot_date=slot.slot_date,
        start_time=slot.start_time,
        end_time=slot.end_time,
        preferred_mode=booking.preferred_mode,
        status=booking.status,
        customer_email_sent=customer_sent,
        owner_email_sent=owner_sent,
        message="Your service appointment has been confirmed! Keep your booking reference for support updates.",
    )
