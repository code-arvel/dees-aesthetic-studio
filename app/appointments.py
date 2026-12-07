from datetime import UTC, date, datetime, time, timedelta

from flask import current_app
from pymongo.errors import DuplicateKeyError

from app.extensions import mongo
from app.notifications import email_job, now_utc, site_url


NOTICE = timedelta(hours=24)
SLOT_STEP = timedelta(minutes=15)
BOOKING_WINDOW_DAYS = 30
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class SlotTaken(Exception):
    pass


def studio_zone():
    return current_app.extensions["studio_zone"]


def studio_time(value, pattern="%a, %d %b %Y at %I:%M %p %Z"):
    return value.astimezone(studio_zone()).strftime(pattern)


def booking_dates(now):
    return (
        (now + NOTICE).astimezone(studio_zone()).date(),
        now.astimezone(studio_zone()).date() + timedelta(days=BOOKING_WINDOW_DAYS),
    )


def bookable_services():
    return mongo.db.lash_styles.find(
        {"active": True, "duration_minutes": {"$gte": 15, "$lte": 480}}
    ).sort("name", 1)


def studio_schedule():
    return mongo.db.studio.find_one({"_id": "schedule"}) or {}


def parse_hours(raw):
    intervals = []
    for part in raw.split(",") if raw.strip() else ():
        opening, closing = (time.fromisoformat(value.strip()) for value in part.split("-"))
        if (
            opening >= closing
            or opening.second or closing.second
            or opening.microsecond or closing.microsecond
            or opening.tzinfo or closing.tzinfo
        ):
            raise ValueError("Use same-day opening and closing times in HH:MM format.")
        intervals.append([opening.strftime("%H:%M"), closing.strftime("%H:%M")])
    intervals.sort()
    if any(left[1] > right[0] for left, right in zip(intervals, intervals[1:])):
        raise ValueError("Working hours for a day cannot overlap.")
    merged = []
    for opening, closing in intervals:
        if merged and opening == merged[-1][1]:
            merged[-1][1] = closing
        else:
            merged.append([opening, closing])
    return merged


def local_boundary(day, wall_time, fold=0):
    local = datetime.combine(day, time.fromisoformat(wall_time), studio_zone()).replace(fold=fold)
    utc = local.astimezone(UTC)
    if utc.astimezone(studio_zone()).replace(tzinfo=None) == local.replace(tzinfo=None):
        return utc
    return None


def reserved_units(start, end):
    while start < end:
        yield start
        start += SLOT_STEP


def available_starts(service, day, now):
    first, last = booking_dates(now)
    if not first <= day <= last:
        return []

    schedule = studio_schedule()
    if day.isoformat() in schedule.get("closures", []):
        return []
    intervals = schedule.get("weekly", {}).get(str(day.weekday()), [])
    if not intervals:
        return []

    expire_pending(now)
    bookings = mongo.db.appointments.find(
        {"studio_day": day.isoformat(), "status": {"$in": ["pending", "confirmed"]}},
        {"reserved_units": 1},
    )
    occupied = {unit for booking in bookings for unit in booking["reserved_units"]}
    duration = timedelta(minutes=service["duration_minutes"])
    starts = []
    for start_text, end_text in intervals:
        start = local_boundary(day, start_text)
        end = local_boundary(day, end_text, fold=1)
        if start is None or end is None:
            continue
        local_start = start.astimezone(studio_zone())
        start += timedelta(minutes=(-local_start.minute) % 15)
        while start + duration <= end:
            if start >= now + NOTICE and occupied.isdisjoint(reserved_units(start, start + duration)):
                starts.append(start)
            start += SLOT_STEP
    return sorted(set(starts))


def booking_messages(booking, event, customer_message, artist_message=None):
    summary = f'{booking["service_name"]}\n{studio_time(booking["start_at"])}'
    jobs = [email_job(
        booking["customer_email"],
        f"Lash Studio • {event}",
        f"{customer_message}\n\n{summary}\n\n{site_url('booking.mine')}",
    )]
    artist_email = current_app.config["STUDIO_NOTIFICATION_EMAIL"]
    if artist_message and artist_email:
        jobs.append(email_job(
            artist_email,
            f"Lash Studio • {event}",
            f"{artist_message}\n\n{summary}\n{booking['customer_email']}\n\n{site_url('studio_admin.dashboard')}",
        ))
    return jobs


def request_appointment(customer, service, start, now):
    day = start.astimezone(studio_zone()).date()
    if start not in available_starts(service, day, now):
        raise SlotTaken

    end = start + timedelta(minutes=service["duration_minutes"])
    booking = {
        "customer_id": customer["_id"],
        "customer_email": customer["email"],
        "customer_name": customer["name"],
        "service_id": service["_id"],
        "service_name": service["name"],
        "studio_day": day.isoformat(),
        "start_at": start,
        "end_at": end,
        "status": "pending",
        "created_at": now,
        "expires_at": now + NOTICE,
        "reserved_units": list(reserved_units(start, end)),
    }
    booking["notifications"] = booking_messages(
        booking, "Appointment requested",
        "We received your request. The studio will confirm whether your appointment is accepted.",
        "A customer requested an appointment. Open your dashboard to respond.",
    )
    try:
        return mongo.db.appointments.insert_one(booking).inserted_id
    except DuplicateKeyError as error:
        raise SlotTaken from error


def change_status(booking, status, conditions, now, event, customer_message, artist_message=None):
    update = {
        "$set": {"status": status, "updated_at": now},
        "$push": {"notifications": {"$each": booking_messages(booking, event, customer_message, artist_message)}},
    }
    if status != "confirmed":
        update["$unset"] = {"reserved_units": ""}
    result = mongo.db.appointments.update_one({"_id": booking["_id"], **conditions}, update)
    return bool(result.modified_count)


def expire_pending(now):
    conditions = {"status": "pending", "expires_at": {"$lte": now}}
    count = 0
    for booking in mongo.db.appointments.find(conditions):
        count += change_status(
            booking, "expired", conditions, now, "Request expired",
            "The studio did not confirm your appointment before the hold expired. You can request another time.",
        )
    return count
