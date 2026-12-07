from datetime import date

from bson import ObjectId
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.accounts import requires_role
from app.appointments import WEEKDAYS, change_status, expire_pending, parse_hours, studio_schedule, studio_zone
from app.extensions import mongo
from app.notifications import now_utc


admin_bp = Blueprint("studio_admin", __name__, url_prefix="/admin")
artist_required = requires_role("artist")


@admin_bp.get("/")
@artist_required
def dashboard():
    now = now_utc()
    expire_pending(now)
    pending = mongo.db.appointments.find({"status": "pending"}).sort("created_at", 1)
    upcoming = mongo.db.appointments.find(
        {"status": "confirmed", "start_at": {"$gt": now}}
    ).sort("start_at", 1)
    return render_template("admin/dashboard.html", pending=list(pending), upcoming=list(upcoming))


@admin_bp.post("/appointments/<booking_id>/<decision>")
@artist_required
def decide(booking_id, decision):
    if not ObjectId.is_valid(booking_id) or decision not in ("accept", "decline", "cancel"):
        abort(404)
    booking = mongo.db.appointments.find_one({"_id": ObjectId(booking_id)})
    if not booking:
        abort(404)
    now = now_utc()
    expire_pending(now)
    status, label, message = {
        "accept": ("confirmed", "Appointment confirmed", "The studio confirmed your appointment."),
        "decline": ("declined", "Request declined", "The studio could not accept this request. You can request another time."),
        "cancel": ("cancelled", "Appointment cancelled", "The studio cancelled this appointment. You can request another time."),
    }[decision]
    conditions = {"start_at": {"$gt": now}}
    if decision == "cancel":
        conditions["status"] = "confirmed"
    else:
        conditions.update(status="pending", expires_at={"$gt": now})
    if change_status(booking, status, conditions, now, label, message):
        flash(label + ".", "success")
    else:
        flash("This request has already changed. Review its current status.", "error")
    return redirect(url_for("studio_admin.dashboard"))


@admin_bp.route("/hours", methods=["GET", "POST"])
@artist_required
def hours():
    schedule = studio_schedule()
    weekly = schedule.get("weekly", {})
    values = {
        index: ", ".join("-".join(interval) for interval in weekly.get(str(index), []))
        for index in range(7)
    }
    today = now_utc().astimezone(studio_zone()).date()
    closures = sorted(day for day in schedule.get("closures", []) if day >= today.isoformat())
    if request.method == "POST":
        values = {index: request.form.get(f"day_{index}", "") for index in range(7)}
        new_weekly = {}
        for index, value in values.items():
            try:
                new_weekly[str(index)] = parse_hours(value)
            except (ValueError, TypeError):
                return render_template(
                    "admin/hours.html", values=values, weekdays=WEEKDAYS, closures=closures, today=today,
                    error=f"{WEEKDAYS[index]} needs valid, non-overlapping hours such as 09:00-12:00, 13:00-17:00.",
                ), 400
        mongo.db.studio.update_one({"_id": "schedule"}, {"$set": {"weekly": new_weekly}}, upsert=True)
        flash("Working hours saved.", "success")
        return redirect(url_for("studio_admin.hours"))
    return render_template("admin/hours.html", values=values, weekdays=WEEKDAYS, closures=closures, today=today)


@admin_bp.post("/hours/closures")
@artist_required
def closure():
    try:
        day = date.fromisoformat(request.form.get("day", ""))
        if day < now_utc().astimezone(studio_zone()).date():
            raise ValueError
    except ValueError:
        flash("Enter today’s date or a future date.", "error")
        return redirect(url_for("studio_admin.hours"))
    action = request.form.get("action")
    if action not in ("add", "remove"):
        abort(400)
    operation = "$addToSet" if action == "add" else "$pull"
    mongo.db.studio.update_one(
        {"_id": "schedule"}, {operation: {"closures": day.isoformat()}}, upsert=action == "add"
    )
    flash("Day marked as closed." if action == "add" else "Closure removed.", "success")
    return redirect(url_for("studio_admin.hours"))


@admin_bp.get("/services")
@artist_required
def services():
    return render_template("admin/services.html", services=list(mongo.db.lash_styles.find().sort("name", 1)))


@admin_bp.route("/services/new", methods=["GET", "POST"])
@admin_bp.route("/services/<service_id>", methods=["GET", "POST"])
@artist_required
def service(service_id=None):
    existing = {}
    if service_id:
        if not ObjectId.is_valid(service_id):
            abort(404)
        existing = mongo.db.lash_styles.find_one({"_id": ObjectId(service_id)})
        if not existing:
            abort(404)
    if request.method == "GET":
        return render_template("admin/service.html", service=existing)

    values = {
        "name": request.form.get("name", "").strip(),
        "description": request.form.get("description", "").strip(),
        "duration_minutes": request.form.get("duration_minutes", "").strip(),
        "active": request.form.get("active") == "true",
    }
    try:
        duration = int(values["duration_minutes"])
        if not (1 <= len(values["name"]) <= 120 and 1 <= len(values["description"]) <= 2000 and 15 <= duration <= 480):
            raise ValueError
    except ValueError:
        return render_template(
            "admin/service.html", service={**existing, **values},
            error="Enter a name, a description, and a duration from 15 to 480 minutes.",
        ), 400
    values["duration_minutes"] = duration
    if service_id:
        mongo.db.lash_styles.update_one({"_id": existing["_id"]}, {"$set": values})
    else:
        mongo.db.lash_styles.insert_one(values)
    flash("Service saved.", "success")
    return redirect(url_for("studio_admin.services"))
