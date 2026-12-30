from datetime import date, timedelta


def _login_admin(client) -> dict:
    res = client.post(
        "/api/admin/auth/login",
        json={"username": "naresh", "password": "TestPassword123!"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_admin_endpoints_reject_unauthenticated_requests(client):
    assert client.get("/api/admin/stats").status_code == 401
    assert client.get("/api/admin/bookings").status_code == 401
    assert client.get("/api/admin/reviews").status_code == 401
    assert client.get("/api/admin/enquiries").status_code == 401
    assert client.get("/api/admin/contacts").status_code == 401
    assert client.get("/api/admin/slots").status_code == 401


def test_admin_review_moderation_and_slot_release_on_cancel(client):
    headers = _login_admin(client)

    # 1. Submit a review publicly -> approve via admin -> check public endpoint
    sub = client.post(
        "/api/reviews",
        json={
            "customer_name": "Lakshmi Narayana",
            "service_type": "CCTV Installation",
            "rating": 5,
            "comment": "Neat cabling and clear mobile view setup for our home.",
        },
    )
    review_id = sub.json()["id"]

    mod = client.patch(
        f"/api/admin/reviews/{review_id}",
        headers=headers,
        json={"status": "approved", "moderator_note": "Verified customer"},
    )
    assert mod.status_code == 200
    assert mod.json()["status"] == "approved"

    pub_reviews = client.get("/api/reviews").json()
    assert pub_reviews["total_approved"] == 1
    assert pub_reviews["average_rating"] == 5.0
    assert "customer_email" not in pub_reviews["reviews"][0]

    # 2. Book a slot, then cancel it in admin -> slot should become available again
    services = client.get("/api/services").json()
    service_id = services[0]["services"][0]["id"]
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    slots = client.get(f"/api/slots?date={tomorrow}").json()
    open_slot_id = slots[0]["id"]

    client.post(
        "/api/bookings",
        json={
            "service_id": service_id,
            "time_slot_id": open_slot_id,
            "customer_name": "Mahesh",
            "customer_phone": "9876543210",
            "customer_email": "mahesh@example.com",
            "customer_address": "Penamaluru",
            "issue_description": "Camera power supply issue",
            "preferred_mode": "Onsite Visit",
        },
    )

    bookings = client.get("/api/admin/bookings", headers=headers).json()
    assert len(bookings) == 1
    booking_id = bookings[0]["id"]

    slots_during = client.get(f"/api/slots?date={tomorrow}").json()
    assert slots_during[0]["is_available"] is False

    cancel_res = client.patch(
        f"/api/admin/bookings/{booking_id}/status",
        headers=headers,
        json={"status": "cancelled"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"

    slots_after = client.get(f"/api/slots?date={tomorrow}").json()
    assert slots_after[0]["is_available"] is True
