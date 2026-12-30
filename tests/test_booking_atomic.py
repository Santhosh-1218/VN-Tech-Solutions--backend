from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from sqlalchemy import select

from app.models import Booking, ServiceItem, TimeSlot


def test_atomic_booking_prevents_double_booking(client, db_session_factory, monkeypatch):
    sent_emails = []

    def fake_send_smtp(settings, to_email, subject, plain_body, html_body):
        sent_emails.append({"to": to_email, "subject": subject})
        return True

    monkeypatch.setattr("app.services.email_service.send_smtp_email", fake_send_smtp)

    with db_session_factory() as db:
        service = db.scalar(select(ServiceItem))
        tomorrow = date.today() + timedelta(days=1)
        slot = db.scalar(
            select(TimeSlot).where(TimeSlot.slot_date == tomorrow, TimeSlot.is_blocked.is_(False))
        )
        service_id = service.id
        slot_id = slot.id

    payload = {
        "service_id": service_id,
        "time_slot_id": slot_id,
        "customer_name": "Ravi Kumar",
        "customer_phone": "9876543210",
        "customer_email": "ravi@example.com",
        "customer_address": "Penamaluru, Vijayawada",
        "device_details": "Hikvision 4CH DVR",
        "issue_description": "No video signal on channel 2 and 3",
        "preferred_mode": "Onsite Visit",
    }

    first = client.post("/api/bookings", json=payload)
    assert first.status_code == 201
    body = first.json()
    assert body["booking_reference"].startswith("VNT-")
    assert body["status"] == "confirmed"
    assert body["service_name"] == "CCTV Repair & DVR Diagnostics"

    # Second booking on the exact same capacity=1 slot must fail with 409 Conflict
    second = client.post("/api/bookings", json=payload)
    assert second.status_code == 409
    assert "no longer available" in second.json()["detail"].lower()

    with db_session_factory() as db:
        bookings = db.scalars(select(Booking)).all()
        assert len(bookings) == 1
        updated_slot = db.scalar(select(TimeSlot).where(TimeSlot.id == slot_id))
        assert updated_slot.booked_count == 1


def test_concurrent_bookings_only_one_succeeds(client, db_session_factory):
    with db_session_factory() as db:
        service = db.scalar(select(ServiceItem))
        tomorrow = date.today() + timedelta(days=1)
        slot = db.scalar(
            select(TimeSlot).where(TimeSlot.slot_date == tomorrow, TimeSlot.is_blocked.is_(False))
        )
        service_id = service.id
        slot_id = slot.id

    def submit_booking(idx: int):
        return client.post(
            "/api/bookings",
            json={
                "service_id": service_id,
                "time_slot_id": slot_id,
                "customer_name": f"Customer {idx}",
                "customer_phone": "9876543210",
                "customer_email": f"cust{idx}@example.com",
                "customer_address": "Ajay Nagar, Penamaluru",
                "issue_description": "Laptop battery drains quickly",
                "preferred_mode": "Workshop Visit",
            },
        )

    with ThreadPoolExecutor(max_workers=5) as pool:
        responses = list(pool.map(submit_booking, range(5)))

    status_codes = [r.status_code for r in responses]
    assert status_codes.count(201) == 1
    assert status_codes.count(409) == 4


def test_blocked_slot_cannot_be_booked(client, db_session_factory):
    with db_session_factory() as db:
        service = db.scalar(select(ServiceItem))
        tomorrow = date.today() + timedelta(days=1)
        blocked_slot = db.scalar(
            select(TimeSlot).where(TimeSlot.slot_date == tomorrow, TimeSlot.is_blocked.is_(True))
        )

    res = client.post(
        "/api/bookings",
        json={
            "service_id": service.id,
            "time_slot_id": blocked_slot.id,
            "customer_name": "Sita Devi",
            "customer_phone": "9123456789",
            "customer_email": "sita@example.com",
            "customer_address": "Poranki, Vijayawada",
            "issue_description": "Printer paper jam error",
            "preferred_mode": "Workshop Visit",
        },
    )
    assert res.status_code == 409
