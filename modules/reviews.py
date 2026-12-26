"""Feature 2: Bike Ratings & Customer Reviews for EcoRide.

Security & Integrity:
- Only authenticated customers with a genuinely ``Completed`` booking for that
  bike may submit a review.
- Enforces rating strictly between 1 and 5.
- Sanitizes review text (strips HTML tags & limits length).
- Prevents duplicate reviews per booking (updates customer's own existing review).
- Customers cannot modify another customer's review.
- Admins can hide/unhide inappropriate reviews without deleting original history.
"""

from __future__ import annotations

import html
import re
from typing import Any

from modules.constants import normalize_id, now_str
from modules.rentals import find_booking_by_id, generate_next_id

MAX_REVIEW_LENGTH = 500
_TAG_RE = re.compile(r"<[^>]+>")


def sanitize_review_text(text: str, max_len: int = MAX_REVIEW_LENGTH) -> str:
    """Strip HTML tags, trim whitespace, and enforce maximum character length."""
    cleaned = _TAG_RE.sub("", text or "").strip()
    cleaned = html.escape(cleaned, quote=False)
    if len(cleaned) > max_len:
        raise ValueError(f"Review text cannot exceed {max_len} characters (got {len(cleaned)}).")
    return cleaned


def submit_or_update_review(
    reviews: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    customer_id: str,
    booking_id: str,
    rating: int,
    comment: str = "",
) -> dict[str, Any]:
    """Create or update a verified customer review for a completed rental."""
    clean_cid = normalize_id(customer_id)
    booking = find_booking_by_id(bookings, booking_id)
    if booking is None:
        raise ValueError(f"Booking '{booking_id}' was not found.")
    if normalize_id(booking.get("customer_id", "")).lower() != clean_cid.lower():
        raise ValueError("Access denied: you can only review your own bookings.")
    if str(booking.get("status", "")).strip() != "Completed":
        raise ValueError(
            f"Only Completed rentals can be reviewed (current status: '{booking.get('status')}')."
        )

    try:
        stars = int(rating)
    except (TypeError, ValueError) as exc:
        raise ValueError("Rating must be an integer between 1 and 5.") from exc
    if stars < 1 or stars > 5:
        raise ValueError("Rating must be between 1 and 5 stars.")

    clean_comment = sanitize_review_text(comment)
    target_bid = normalize_id(booking["booking_id"]).lower()

    # Check for existing review on this booking (update instead of duplicate)
    for existing in reviews:
        if normalize_id(existing.get("booking_id", "")).lower() == target_bid:
            if normalize_id(existing.get("customer_id", "")).lower() != clean_cid.lower():
                raise ValueError("Access denied: cannot modify another customer's review.")
            existing["rating"] = stars
            existing["comment"] = clean_comment
            existing["updated_at"] = now_str()
            return existing

    rev_id = generate_next_id(reviews, "review_id", "REV-", start=1001)
    record = {
        "review_id": rev_id,
        "booking_id": booking["booking_id"],
        "bike_id": booking["bike_id"],
        "customer_id": clean_cid,
        "rating": stars,
        "comment": clean_comment,
        "status": "approved",  # approved | hidden
        "reported": False,
        "created_at": now_str(),
        "updated_at": now_str(),
    }
    reviews.append(record)
    return record


def moderate_review(
    reviews: list[dict[str, Any]],
    review_id: str,
    new_status: str,
    moderator_note: str = "",
) -> dict[str, Any]:
    """Hide or approve a review without altering original rating or review text."""
    if new_status not in ("approved", "hidden"):
        raise ValueError("Moderation status must be 'approved' or 'hidden'.")
    target = normalize_id(review_id).lower()
    for rev in reviews:
        if normalize_id(rev.get("review_id", "")).lower() == target:
            rev["status"] = new_status
            rev["moderator_note"] = (moderator_note or "").strip()
            rev["updated_at"] = now_str()
            return rev
    raise ValueError(f"Review '{review_id}' was not found.")


def get_bike_rating_summary(reviews: list[dict[str, Any]], bike_id: str) -> dict[str, Any]:
    """Compute average rating, review count, and star distribution for one bike."""
    target = normalize_id(bike_id).lower()
    approved = [
        r for r in reviews
        if normalize_id(r.get("bike_id", "")).lower() == target
        and str(r.get("status", "approved")) == "approved"
    ]
    dist = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    if not approved:
        return {"average_rating": None, "count": 0, "distribution": dist, "reviews": []}

    total = 0
    for r in approved:
        st_val = max(1, min(5, int(r.get("rating", 5))))
        dist[st_val] += 1
        total += st_val

    approved.sort(key=lambda x: str(x.get("updated_at", x.get("created_at", ""))), reverse=True)
    return {
        "average_rating": round(total / len(approved), 1),
        "count": len(approved),
        "distribution": dist,
        "reviews": approved,
    }


def get_all_bike_rating_summaries(reviews: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Aggregate ratings for all bikes in a single pass."""
    buckets: dict[str, list[int]] = {}
    for r in reviews:
        if str(r.get("status", "approved")) != "approved":
            continue
        bid = normalize_id(r.get("bike_id", "")).lower()
        buckets.setdefault(bid, []).append(max(1, min(5, int(r.get("rating", 5)))))
    return {
        bid: {"average_rating": round(sum(vals) / len(vals), 1), "count": len(vals)}
        for bid, vals in buckets.items()
    }


def render_stars(rating: float | None) -> str:
    """Return compact star icon string for UI display."""
    if rating is None:
        return "No reviews yet"
    full = int(round(rating))
    return "★" * full + "☆" * (5 - full)
