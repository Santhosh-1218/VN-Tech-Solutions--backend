"""
Local CLI script for moderating customer reviews.

Examples:
  python scripts/moderate_reviews.py list --status pending
  python scripts/moderate_reviews.py approve --id 1 --note "Verified service customer"
  python scripts/moderate_reviews.py reject --id 2 --note "Spam"
"""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Review


def cmd_list(status_filter: str | None) -> None:
    db = SessionLocal()
    try:
        stmt = select(Review).order_by(Review.created_at.desc())
        if status_filter:
            stmt = stmt.where(Review.status == status_filter)
        reviews = db.scalars(stmt).all()
        if not reviews:
            print("No reviews found.")
            return
        for r in reviews:
            print(
                f"[{r.id}] ({r.status.upper()}) {r.rating}/5 by {r.customer_name} "
                f"[{r.service_type}] - {r.comment}"
            )
    finally:
        db.close()


def cmd_moderate(review_id: int, new_status: str, note: str | None) -> None:
    db = SessionLocal()
    try:
        review = db.scalar(select(Review).where(Review.id == review_id))
        if not review:
            print(f"Review ID {review_id} not found.")
            sys.exit(1)
        review.status = new_status
        review.moderator_note = note
        review.moderated_at = datetime.now(timezone.utc)
        db.commit()
        print(f"Review {review.id} marked as '{new_status}'.")
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Moderate customer reviews locally.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_list = subparsers.add_parser("list", help="List reviews")
    p_list.add_argument("--status", choices=["pending", "approved", "rejected"], default=None)

    p_app = subparsers.add_parser("approve", help="Approve a review")
    p_app.add_argument("--id", type=int, required=True)
    p_app.add_argument("--note", type=str, default=None)

    p_rej = subparsers.add_parser("reject", help="Reject a review")
    p_rej.add_argument("--id", type=int, required=True)
    p_rej.add_argument("--note", type=str, default=None)

    args = parser.parse_args()
    if args.command == "list":
        cmd_list(args.status)
    elif args.command == "approve":
        cmd_moderate(args.id, "approved", args.note)
    elif args.command == "reject":
        cmd_moderate(args.id, "rejected", args.note)


if __name__ == "__main__":
    main()
