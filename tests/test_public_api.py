from datetime import date, timedelta


def test_public_services_and_slots_no_pii_exposed(client):
    services_res = client.get("/api/services")
    assert services_res.status_code == 200
    categories = services_res.json()
    assert len(categories) == 1
    assert categories[0]["services"][0]["name"] == "CCTV Repair & DVR Diagnostics"

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    slots_res = client.get(f"/api/slots?date={tomorrow}")
    assert slots_res.status_code == 200
    slots = slots_res.json()
    assert len(slots) == 2
    assert slots[0]["is_available"] is True
    assert slots[1]["is_available"] is False
    # Ensure no customer fields exist on slot response
    assert "customer_name" not in slots[0]
    assert "customer_phone" not in slots[0]

    # Public bookings GET must not exist (405 Method Not Allowed)
    get_bookings_res = client.get("/api/bookings")
    assert get_bookings_res.status_code == 405


def test_product_enquiry_and_contact_submission(client):
    enq = client.post(
        "/api/enquiries",
        json={
            "product_name": "4CH Full HD CCTV Kit",
            "category": "CCTV & Security",
            "customer_name": "Kiran Rao",
            "customer_phone": "9848012345",
            "customer_email": "kiran@example.com",
            "quantity": 2,
            "message": "Need quote with installation near Penamaluru Bus Stand.",
        },
    )
    assert enq.status_code == 201
    assert enq.json()["status"] == "new"

    contact = client.post(
        "/api/contact",
        json={
            "customer_name": "Anil Babu",
            "customer_phone": "9848098765",
            "subject": "Office Printer AMC",
            "message": "Looking for monthly printer servicing for 3 laser printers.",
        },
    )
    assert contact.status_code == 201
    assert contact.json()["status"] == "new"


def test_reviews_start_empty_and_require_moderation(client):
    initial = client.get("/api/reviews")
    assert initial.status_code == 200
    assert initial.json()["total_approved"] == 0
    assert initial.json()["reviews"] == []

    submit = client.post(
        "/api/reviews",
        json={
            "customer_name": "Prasad Reddy",
            "customer_email": "prasad@example.com",
            "service_type": "Laptop SSD Upgrade",
            "rating": 5,
            "comment": "Very fast SSD upgrade and clean Windows installation.",
        },
    )
    assert submit.status_code == 201
    assert submit.json()["status"] == "pending"

    # Must still NOT appear publicly until moderated
    after_submit = client.get("/api/reviews")
    assert after_submit.status_code == 200
    assert after_submit.json()["total_approved"] == 0
    assert after_submit.json()["reviews"] == []


def test_invalid_phone_rejected(client):
    res = client.post(
        "/api/contact",
        json={
            "customer_name": "Test User",
            "customer_phone": "12345",
            "subject": "Help",
            "message": "Testing invalid phone rejection.",
        },
    )
    assert res.status_code == 422


def test_simple_workshop_booking_allows_minimal_fields(client, db_session_factory):
    from datetime import date, timedelta
    from sqlalchemy import select
    from app.models import ServiceItem, TimeSlot

    with db_session_factory() as db:
        service = db.scalar(select(ServiceItem))
        tomorrow = date.today() + timedelta(days=1)
        slot = db.scalar(
            select(TimeSlot).where(TimeSlot.slot_date == tomorrow, TimeSlot.is_blocked.is_(False))
        )

    # Onsite visit without address should be rejected
    onsite_missing_addr = client.post(
        "/api/bookings",
        json={
            "service_id": service.id,
            "time_slot_id": slot.id,
            "customer_name": "Suresh",
            "customer_phone": "9876543210",
            "customer_email": "suresh@example.com",
            "preferred_mode": "Onsite Visit",
        },
    )
    assert onsite_missing_addr.status_code == 422

    # Workshop visit with minimal fields (name, phone, email only) succeeds
    simple_ok = client.post(
        "/api/bookings",
        json={
            "service_id": service.id,
            "time_slot_id": slot.id,
            "customer_name": "Suresh",
            "customer_phone": "9876543210",
            "customer_email": "suresh@example.com",
            "preferred_mode": "Workshop Visit",
        },
    )
    assert simple_ok.status_code == 201
    assert simple_ok.json()["booking_reference"].startswith("VNT-")
