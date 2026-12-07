from datetime import UTC, date, datetime

from bson import ObjectId
from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

from app.accounts import requires_role
from app.appointments import (
    NOTICE, SlotTaken, available_starts, bookable_services, booking_dates, change_status,
    expire_pending, request_appointment, studio_zone,
)
from app.database import ensure_indexes
from app.extensions import mongo
from app.notifications import now_utc


booking_bp = Blueprint("booking", __name__)
customer_required = requires_role("customer", verified=True)


def render_booking(values, now, error=None, status=200):
    services = list(bookable_services())
    selected = next((service for service in services if str(service["_id"]) == values.get("service")), None)
    first, last = booking_dates(now)
    try:
        day = date.fromisoformat(values.get("day", ""))
    except ValueError:
        day = first
    if not first <= day <= last:
        day = first
        error = error or "Choose a date within the booking window."
    starts = available_starts(selected, day, now) if selected else []
    return render_template(
        "booking/new.html", services=services, selected=selected, day=day,
        first=first, last=last, starts=starts, error=error,
    ), status


@booking_bp.route("/book", methods=["GET", "POST"])
@customer_required
def new():
    now = now_utc()
    if request.method == "GET":
        return render_booking(request.args, now)

    ensure_indexes()
    service_id = request.form.get("service")
    service = next(
        (item for item in bookable_services() if str(item["_id"]) == service_id), None
    )
    if not service or request.form.get("duration") != str(service["duration_minutes"]):
        return render_booking(request.form, now, "That service has changed. Review the updated options.", 409)
    try:
        start = datetime.fromisoformat(request.form.get("start", ""))
        day = date.fromisoformat(request.form.get("day", ""))
        if start.tzinfo is None or start.astimezone(studio_zone()).date() != day:
            raise ValueError
        start = start.astimezone(UTC)
    except (ValueError, OverflowError):
        return render_booking(request.form, now, "Choose an appointment time from the list.", 400)

    try:
        request_appointment(g.user, service, start, now)
    except SlotTaken:
        return render_booking(request.form, now, "That time is no longer available. Choose another time.", 409)
    flash("Your request was sent. The studio will confirm your appointment after reviewing it.", "success")
    return redirect(url_for("booking.mine"))


@booking_bp.get("/appointments")
@customer_required
def mine():
    now = now_utc()
    expire_pending(now)
    query = {"customer_id": g.user["_id"]}
    active = list(mongo.db.appointments.find({
        **query, "status": {"$in": ["pending", "confirmed"]}, "start_at": {"$gt": now},
    }).sort("start_at", 1))
    history = mongo.db.appointments.find({
        **query, "$or": [{"status": {"$nin": ["pending", "confirmed"]}}, {"start_at": {"$lte": now}}],
    }).sort("start_at", -1).limit(30)
    return render_template(
        "booking/mine.html", active=active, history=list(history), cancellation_cutoff=now + NOTICE,
        contact_email=current_app.config["STUDIO_CONTACT_EMAIL"],
    )


@booking_bp.post("/appointments/<booking_id>/cancel")
@customer_required
def cancel(booking_id):
    if not ObjectId.is_valid(booking_id):
        abort(404)
    query = {"_id": ObjectId(booking_id), "customer_id": g.user["_id"]}
    booking = mongo.db.appointments.find_one(query)
    if not booking:
        abort(404)
    now = now_utc()
    expire_pending(now)
    pending = booking["status"] == "pending"
    conditions = {"customer_id": g.user["_id"], "status": "pending", "expires_at": {"$gt": now}} if pending else {
        "customer_id": g.user["_id"], "status": "confirmed", "start_at": {"$gte": now + NOTICE},
    }
    if change_status(
        booking, "cancelled", conditions, now, "Appointment cancelled",
        "You cancelled this appointment request." if pending else "You cancelled this appointment.",
        "A customer withdrew an appointment request." if pending else "A customer cancelled a confirmed appointment.",
    ):
        flash("Your request was withdrawn." if pending else "Your appointment was cancelled.", "success")
    else:
        flash("This appointment can no longer be cancelled online.", "error")
    return redirect(url_for("booking.mine"))
