from datetime import date, timedelta
from unittest.mock import MagicMock

from sqlalchemy import select

from app.config import Settings, get_settings
from app.main import app
from app.models import ServiceItem, TimeSlot


def test_booking_sends_customer_and_owner_emails_via_smtp(
    client, db_session_factory, test_db_path, monkeypatch
):
    smtp_settings = Settings(
        database_url=f"sqlite:///{test_db_path.as_posix()}",
        rate_limit_enabled=False,
        smtp_enabled=True,
        smtp_host="smtp.example.test",
        smtp_port=587,
        smtp_use_tls=True,
        smtp_username="nareshvaddeboina2@gmail.com",
        smtp_password="app-password",
        smtp_from_email="nareshvaddeboina2@gmail.com",
        owner_notification_email="nareshvaddeboina2@gmail.com",
    )
    app.dependency_overrides[get_settings] = lambda: smtp_settings

    sent_messages = []
    mock_server = MagicMock()
    mock_server.__enter__.return_value = mock_server
    mock_server.send_message.side_effect = lambda msg: sent_messages.append(msg)

    monkeypatch.setattr("app.services.email_service.smtplib.SMTP", lambda *_a, **_kw: mock_server)

    with db_session_factory() as db:
        service = db.scalar(select(ServiceItem))
        tomorrow = date.today() + timedelta(days=1)
        slot = db.scalar(
            select(TimeSlot).where(TimeSlot.slot_date == tomorrow, TimeSlot.is_blocked.is_(False))
        )

    res = client.post(
        "/api/bookings",
        json={
            "service_id": service.id,
            "time_slot_id": slot.id,
            "customer_name": "Venkat Rao",
            "customer_phone": "9876543210",
            "customer_email": "venkat@example.com",
            "customer_address": "Penamaluru, Vijayawada",
            "device_details": "Dell Inspiron 15",
            "issue_description": "Screen flickering and SSD upgrade needed",
            "preferred_mode": "Workshop Visit",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["customer_email_sent"] is True
    assert data["owner_email_sent"] is True

    assert len(sent_messages) == 2
    recipients = {msg["To"] for msg in sent_messages}
    assert recipients == {"venkat@example.com", "nareshvaddeboina2@gmail.com"}
    assert any(data["booking_reference"] in msg["Subject"] for msg in sent_messages)
