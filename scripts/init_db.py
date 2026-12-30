"""
Initialize the VN Tech Solutions database:
- Creates all SQLAlchemy tables (SQLite or PostgreSQL).
- Seeds sample service categories & bookable service items if empty.
- Seeds default appointment time slots for the next 14 days if missing.
- Never seeds fake customer reviews.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import ServiceCategory, ServiceItem, TimeSlot
from app.routers.admin import DEFAULT_DAILY_WINDOWS

SAMPLE_CATALOG = [
    {
        "name": "CCTV & Security Systems",
        "slug": "cctv-security-systems",
        "description": "HD/IP camera installation, DVR/NVR setup, mobile live view configuration, and periodic maintenance for homes and businesses.",
        "icon_name": "Camera",
        "display_order": 1,
        "services": [
            {
                "name": "New CCTV Installation & Site Survey",
                "slug": "new-cctv-installation-survey",
                "short_description": "Complete site inspection, camera placement planning, cabling, DVR/NVR setup, and mobile app configuration.",
                "estimated_duration": "2 - 4 hours",
                "starting_price_label": "Contact for Details",
                "service_mode": "Onsite Visit",
            },
            {
                "name": "CCTV Troubleshooting, DVR/NVR & Hard Drive Repair",
                "slug": "cctv-troubleshooting-dvr-repair",
                "short_description": "Fix no-signal cameras, IR night vision faults, SMPS power issues, mobile view errors, and surveillance HDD replacement.",
                "estimated_duration": "60 - 90 mins",
                "starting_price_label": "Inspection & Quote",
                "service_mode": "Workshop & Onsite",
            },
            {
                "name": "Annual CCTV Maintenance Checkup",
                "slug": "annual-cctv-maintenance",
                "short_description": "Lens cleaning, connector weatherproofing, storage health verification, and firmware checkup.",
                "estimated_duration": "60 mins",
                "starting_price_label": "Inspection & Quote",
                "service_mode": "Onsite Visit",
            },
        ],
    },
    {
        "name": "Laptops & Computers",
        "slug": "laptops-computers",
        "description": "Chip-level motherboard diagnostics, screen & battery replacement, SSD/RAM upgrades, OS installation, and custom desktop builds.",
        "icon_name": "Laptop",
        "display_order": 2,
        "services": [
            {
                "name": "Laptop Hardware Repair & Screen/Battery Replacement",
                "slug": "laptop-hardware-repair",
                "short_description": "Keyboard, hinge, LCD/LED display, DC jack, fan thermal servicing, and genuine battery replacement.",
                "estimated_duration": "60 - 120 mins",
                "starting_price_label": "Inspection & Quote",
                "service_mode": "Workshop Visit",
            },
            {
                "name": "SSD & RAM Speed Upgrade + OS Installation",
                "slug": "ssd-ram-upgrade-os",
                "short_description": "Boost slow laptops or desktops with NVMe/SATA SSD upgrades, RAM expansion, data backup, and clean OS + driver setup.",
                "estimated_duration": "60 - 90 mins",
                "starting_price_label": "Inspection & Quote",
                "service_mode": "Workshop Visit",
            },
            {
                "name": "Desktop PC Assembly & Motherboard Diagnostics",
                "slug": "desktop-pc-diagnostics",
                "short_description": "No-display troubleshooting, SMPS power supply testing, custom office/gaming PC assembly, and thermal maintenance.",
                "estimated_duration": "90 mins",
                "starting_price_label": "Inspection & Quote",
                "service_mode": "Workshop & Onsite",
            },
        ],
    },
    {
        "name": "Printers & Scanners",
        "slug": "printers-scanners",
        "description": "Ink-tank, laser, and multifunction printer servicing, paper jam fixes, printhead cleaning, and cartridge refilling.",
        "icon_name": "Printer",
        "display_order": 3,
        "services": [
            {
                "name": "Ink-Tank & Laser Printer Servicing",
                "slug": "inktank-laser-printer-service",
                "short_description": "Resolve paper feed jams, fuser/roller wear, inkpad resets, and poor print quality across major printer brands.",
                "estimated_duration": "60 mins",
                "starting_price_label": "Inspection & Quote",
                "service_mode": "Workshop & Onsite",
            },
            {
                "name": "Toner Refill, Drum Replacement & Printhead Cleaning",
                "slug": "toner-refill-printhead-cleaning",
                "short_description": "Clean ink-tank head flushing, laser toner cartridge refilling, and Wi-Fi network printer configuration.",
                "estimated_duration": "45 mins",
                "starting_price_label": "Inspection & Quote",
                "service_mode": "Workshop Visit",
            },
        ],
    },
    {
        "name": "Networking & Technical Support",
        "slug": "networking-technical-support",
        "description": "Wi-Fi router setup, structured LAN cabling, data recovery, antivirus protection, and small-office IT support.",
        "icon_name": "Cpu",
        "display_order": 4,
        "services": [
            {
                "name": "Office Wi-Fi, Router & LAN Cabling Setup",
                "slug": "wifi-lan-cabling-setup",
                "short_description": "Structured Ethernet cabling, switch configuration, Wi-Fi coverage optimization, and shared printer networking.",
                "estimated_duration": "90 mins",
                "starting_price_label": "Inspection & Quote",
                "service_mode": "Onsite Visit",
            },
            {
                "name": "Software Troubleshooting, Virus Removal & Data Recovery",
                "slug": "software-virus-data-recovery",
                "short_description": "Malware cleanup, boot repair, driver optimization, and logical data recovery from HDD/SSD/USB drives.",
                "estimated_duration": "60 - 120 mins",
                "starting_price_label": "Inspection & Quote",
                "service_mode": "Workshop Visit",
            },
        ],
    },
]


def seed_database(days_ahead: int = 14) -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for cat_data in SAMPLE_CATALOG:
            category = db.scalar(
                select(ServiceCategory).where(ServiceCategory.slug == cat_data["slug"])
            )
            if not category:
                category = ServiceCategory(
                    name=cat_data["name"],
                    slug=cat_data["slug"],
                    description=cat_data["description"],
                    icon_name=cat_data["icon_name"],
                    display_order=cat_data["display_order"],
                    is_active=True,
                )
                db.add(category)
                db.flush()

            for item_data in cat_data["services"]:
                exists = db.scalar(
                    select(ServiceItem).where(ServiceItem.slug == item_data["slug"])
                )
                if not exists:
                    db.add(
                        ServiceItem(
                            category_id=category.id,
                            name=item_data["name"],
                            slug=item_data["slug"],
                            short_description=item_data["short_description"],
                            estimated_duration=item_data["estimated_duration"],
                            starting_price_label=item_data["starting_price_label"],
                            service_mode=item_data["service_mode"],
                            is_active=True,
                        )
                    )

        today = date.today()
        created_slots = 0
        for offset in range(days_ahead):
            slot_day = today + timedelta(days=offset)
            # Keep Sundays closed by default (can be enabled via manage_slots.py or Admin Dashboard)
            if slot_day.weekday() == 6:
                continue
            for start_time, end_time in DEFAULT_DAILY_WINDOWS:
                exists = db.scalar(
                    select(TimeSlot.id).where(
                        TimeSlot.slot_date == slot_day,
                        TimeSlot.start_time == start_time,
                    )
                )
                if not exists:
                    db.add(
                        TimeSlot(
                            slot_date=slot_day,
                            start_time=start_time,
                            end_time=end_time,
                            capacity=1,
                            is_blocked=False,
                        )
                    )
                    created_slots += 1

        db.commit()
        print(f"Database initialized successfully. Added {created_slots} upcoming time slots.")
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
