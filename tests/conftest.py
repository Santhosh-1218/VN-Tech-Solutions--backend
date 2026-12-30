import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import app
from app.models import ServiceCategory, ServiceItem, TimeSlot
from app.security import rate_limiter


@pytest.fixture()
def test_db_path(tmp_path: Path) -> Path:
    return tmp_path / "test_vn_tech.db"


@pytest.fixture()
def test_settings(test_db_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{test_db_path.as_posix()}",
        rate_limit_enabled=True,
        rate_limit_max_requests=100,
        rate_limit_write_max_requests=30,
        smtp_enabled=False,
        admin_username="naresh",
        admin_password="TestPassword123!",
        admin_secret_key="test-secret-key-at-least-32-characters-long",
    )


@pytest.fixture()
def db_session_factory(test_settings: Settings):
    engine = create_engine(
        test_settings.database_url,
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA busy_timeout=5000;")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    db = TestingSessionLocal()
    try:
        cat = ServiceCategory(
            name="CCTV & Security Systems",
            slug="cctv-security",
            description="CCTV sales and support",
            icon_name="Camera",
            display_order=1,
            is_active=True,
        )
        db.add(cat)
        db.flush()

        service = ServiceItem(
            category_id=cat.id,
            name="CCTV Repair & DVR Diagnostics",
            slug="cctv-repair-dvr",
            short_description="Camera and DVR troubleshooting",
            estimated_duration="60 mins",
            starting_price_label="Inspection & Quote",
            service_mode="Workshop & Onsite",
            is_active=True,
        )
        db.add(service)

        tomorrow = date.today() + timedelta(days=1)
        slot_open = TimeSlot(
            slot_date=tomorrow,
            start_time="10:30",
            end_time="11:30",
            capacity=1,
            booked_count=0,
            is_blocked=False,
        )
        slot_blocked = TimeSlot(
            slot_date=tomorrow,
            start_time="11:30",
            end_time="12:30",
            capacity=1,
            booked_count=0,
            is_blocked=True,
            notes="Reserved",
        )
        db.add_all([slot_open, slot_blocked])
        db.commit()
    finally:
        db.close()

    yield TestingSessionLocal
    engine.dispose()


@pytest.fixture()
def client(db_session_factory, test_settings: Settings) -> Generator[TestClient, None, None]:
    rate_limiter.reset()

    def override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    rate_limiter.reset()
