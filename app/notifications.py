from datetime import UTC, datetime, timedelta
from json import dumps
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from bson import ObjectId
from flask import current_app, has_request_context, url_for

from app.extensions import mongo


RETRY_MINUTES = (1, 5, 30, 120, 360)


def now_utc():
    return datetime.now(UTC)


def site_url(endpoint, **values):
    if not has_request_context():
        with current_app.test_request_context():
            return site_url(endpoint, **values)
    return current_app.config["APP_BASE_URL"] + url_for(endpoint, _external=False, **values)


def email_job(to, subject, text):
    now = now_utc()
    return {
        "_id": ObjectId(),
        "to": to,
        "subject": subject,
        "text": text,
        "state": "pending",
        "attempts": 0,
        "next_attempt": now,
        "created_at": now,
    }


def resend(job):
    message = Request(
        "https://api.resend.com/emails",
        data=dumps({
            "from": current_app.config["MAIL_FROM"],
            "to": [job["to"]],
            "subject": job["subject"],
            "text": job["text"],
        }).encode(),
        headers={
            "Authorization": "Bearer " + current_app.config["RESEND_API_KEY"],
            "Content-Type": "application/json",
            "Idempotency-Key": str(job["_id"]),
            "User-Agent": "LashStudio/1.0",
        },
        method="POST",
    )
    with urlopen(message, timeout=10):
        pass


def deliver_due_emails(limit=100):
    if not (current_app.config["RESEND_API_KEY"] and current_app.config["MAIL_FROM"]):
        return 0

    attempted = 0
    for collection in (mongo.db.users, mongo.db.appointments):
        while attempted < limit:
            now = now_utc()
            due = {"state": "pending", "next_attempt": {"$lte": now}}
            document = collection.find_one(
                {"notifications": {"$elemMatch": due}},
                {"notifications": {"$elemMatch": due}},
            )
            if not document:
                break

            job = document["notifications"][0]
            lease = ObjectId()
            scope = {"_id": document["_id"]}
            claim = collection.update_one(
                {**scope, "notifications": {"$elemMatch": {**due, "_id": job["_id"]}}},
                {"$set": {"notifications.$.lease": lease,
                          "notifications.$.next_attempt": now + timedelta(minutes=2)},
                 "$inc": {"notifications.$.attempts": 1}},
            )
            if not claim.modified_count:
                continue

            attempted += 1
            scope["notifications"] = {"$elemMatch": {"_id": job["_id"], "lease": lease}}
            finish_delivery(collection, scope, job, now)
    return attempted


def finish_delivery(collection, scope, job, now):
    deadline = min(job.get("expires_at", now + timedelta(days=1)), job["created_at"] + timedelta(hours=23))
    state = "expired"
    retryable = False
    if now < deadline:
        state = "failed"
        try:
            resend(job)
            state = "sent"
        except HTTPError as error:
            retryable = error.code in (408, 429) or error.code >= 500
            current_app.logger.warning("Email %s returned HTTP %s", job["_id"], error.code)
        except (URLError, TimeoutError, OSError):
            retryable = True
            current_app.logger.warning("Email %s could not reach Resend", job["_id"])

    attempts = job["attempts"]
    if retryable and attempts < len(RETRY_MINUTES) and now + timedelta(minutes=RETRY_MINUTES[attempts]) < deadline:
        collection.update_one(scope, {
            "$set": {"notifications.$.next_attempt": now + timedelta(minutes=RETRY_MINUTES[attempts])},
            "$unset": {"notifications.$.lease": ""},
        })
        return

    if state == "failed":
        current_app.logger.error("Email %s could not be delivered after %s attempts", job["_id"], attempts + 1)
    collection.update_one(scope, {
        "$set": {"notifications.$.state": state, "notifications.$.finished_at": now_utc()},
        "$unset": {"notifications.$.lease": "", "notifications.$.text": ""},
    })
