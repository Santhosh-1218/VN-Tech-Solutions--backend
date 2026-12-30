"""
Local CLI script for managing appointment time slots without exposing public admin endpoints.

Examples:
  python scripts/manage_slots.py list --date 2026-12-30
  python scripts/manage_slots.py generate --start 2026-12-30 --days 14 --capacity 1
  python scripts/manage_slots.py block --slot-id 5 --note "Holiday"
  python scripts/manage_slots.py unblock --slot-id 5
"""

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy import select

from app.database import SessionLocal
from app.models import TimeSlot
from app.routers.admin import DEFAULT_DAILY_WINDOWS


def cmd_list(target_date: date | None) -> None:
    db = SessionLocal()
    try:
        stmt = select(TimeSlot).order_by(TimeSlot.slot_date, TimeSlot.start_time)
        if target_date:
            stmt = stmt.where(TimeSlot.slot_date == target_date)
        else:
            stmt = stmt.where(TimeSlot.slot_date >= date.today())
        slots = db.scalars(stmt).all()
        if not slots:
            print("No matching time slots found.")
            return
        print(f"{'ID':<5} {'Date':<12} {'Window':<15} {'Booked/Cap':<12} {'Blocked':<8} Notes")
        print("-" * 72)
        for s in slots:
            print(
                f"{s.id:<5} {s.slot_date.isoformat():<12} "
                f"{s.start_time}-{s.end_time:<9} {s.booked_count}/{s.capacity:<9} "
                f"{str(s.is_blocked):<8} {s.notes or ''}"
            )
    finally:
        db.close()


def cmd_generate(start_date: date, days: int, capacity: int, include_sundays: bool) -> None:
    db = SessionLocal()
    try:
        created = 0
        for offset in range(days):
            day = start_date + timedelta(days=offset)
            if not include_sundays and day.weekday() == 6:
                continue
            for start_time, end_time in DEFAULT_DAILY_WINDOWS:
                exists = db.scalar(
                    select(TimeSlot.id).where(
                        TimeSlot.slot_date == day,
                        TimeSlot.start_time == start_time,
                    )
                )
                if not exists:
                    db.add(
                        TimeSlot(
                            slot_date=day,
                            start_time=start_time,
                            end_time=end_time,
                            capacity=capacity,
                            is_blocked=False,
                        )
                    )
                    created += 1
        db.commit()
        print(f"Generated {created} new time slot(s).")
    finally:
        db.close()


def cmd_set_blocked(slot_id: int, blocked: bool, note: str | None) -> None:
    db = SessionLocal()
    try:
        slot = db.scalar(select(TimeSlot).where(TimeSlot.id == slot_id))
        if not slot:
            print(f"Slot ID {slot_id} not found.")
            sys.exit(1)
        slot.is_blocked = blocked
        if note is not None:
            slot.notes = note
        db.commit()
        state = "blocked" if blocked else "unblocked"
        print(f"Slot {slot.id} ({slot.slot_date} {slot.start_time}-{slot.end_time}) is now {state}.")
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage VN Tech Solutions appointment slots.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_list = subparsers.add_parser("list", help="List upcoming or date-specific slots")
    p_list.add_argument("--date", type=date.fromisoformat, default=None, help="YYYY-MM-DD")

    p_gen = subparsers.add_parser("generate", help="Generate standard daily slots")
    p_gen.add_argument("--start", type=date.fromisoformat, default=date.today())
    p_gen.add_argument("--days", type=int, default=14)
    p_gen.add_argument("--capacity", type=int, default=1)
    p_gen.add_argument("--include-sundays", action="store_true")

    p_block = subparsers.add_parser("block", help="Block a slot")
    p_block.add_argument("--slot-id", type=int, required=True)
    p_block.add_argument("--note", type=str, default=None)

    p_unblock = subparsers.add_parser("unblock", help="Unblock a slot")
    p_unblock.add_argument("--slot-id", type=int, required=True)

    args = parser.parse_args()
    if args.command == "list":
        cmd_list(args.date)
    elif args.command == "generate":
        cmd_generate(args.start, args.days, args.capacity, args.include_sundays)
    elif args.command == "block":
        cmd_set_blocked(args.slot_id, True, args.note)
    elif args.command == "unblock":
        cmd_set_blocked(args.slot_id, False, None)


if __name__ == "__main__":
    main()
