from datetime import timedelta
from functools import wraps
from hashlib import sha256
from secrets import token_urlsafe

from bson import ObjectId
from email_validator import EmailNotValidError, validate_email
from flask import abort, flash, g, redirect, request, session, url_for
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from werkzeug.security import generate_password_hash

from app.database import ensure_indexes
from app.extensions import mongo
from app.notifications import email_job, now_utc, site_url


DUMMY_PASSWORD_HASH = generate_password_hash(token_urlsafe())


def normalized_email(value):
    try:
        return validate_email(value.strip(), check_deliverability=False).normalized.casefold()
    except EmailNotValidError:
        return None


def password_is_valid(password):
    return 12 <= len(password) <= 128


def load_user():
    g.user = None
    user_id = session.get("user_id")
    if not ObjectId.is_valid(user_id):
        return
    user = mongo.db.users.find_one(
        {"_id": ObjectId(user_id)}, {"notifications": 0, "verify": 0, "reset": 0}
    )
    if user and user["session_version"] == session.get("session_version"):
        g.user = user
    else:
        session.clear()


def start_session(user):
    session.clear()
    session["user_id"] = str(user["_id"])
    session["session_version"] = user["session_version"]
    session.permanent = True


def requires_role(role, *, verified=False):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("auth.login"))
            if g.user["role"] != role:
                abort(403)
            if verified and not g.user["verified"]:
                return redirect(url_for("auth.verify_notice"))
            return view(*args, **kwargs)
        return wrapped
    return decorate


def rate_limit(action, email=None, *, account_limit=6, ip_limit=40):
    ensure_indexes()
    now = now_utc()
    window = int(now.timestamp()) // 900
    keys = [("ip", request.remote_addr or "unknown", ip_limit)]
    if email:
        keys.append(("email", email, account_limit))
    for kind, value, limit in keys:
        key = sha256(f"{action}:{kind}:{value}:{window}".encode()).hexdigest()
        update = {"$inc": {"count": 1}, "$setOnInsert": {"expires_at": now + timedelta(minutes=30)}}
        try:
            result = mongo.db.auth_limits.find_one_and_update(
                {"_id": key}, update, upsert=True, return_document=ReturnDocument.AFTER
            )
        except DuplicateKeyError:
            result = mongo.db.auth_limits.find_one_and_update(
                {"_id": key}, {"$inc": {"count": 1}}, return_document=ReturnDocument.AFTER
            )
        if result["count"] > limit:
            abort(429)


def action_email(user, action):
    token = token_urlsafe(32)
    is_verification = action == "verify"
    expires_at = now_utc() + (timedelta(hours=24) if is_verification else timedelta(hours=1))
    link = site_url(f"auth.{action}_email", user_id=user["_id"], token=token)
    purpose = "Verify your email" if is_verification else "Reset your password"
    job = email_job(user["email"], f"{purpose} · Lash Studio", f"{purpose} using this link:\n\n{link}")
    job["expires_at"] = expires_at
    return {"digest": sha256(token.encode()).hexdigest(), "expires_at": expires_at}, job


def queue_account_email(user, action):
    credential, job = action_email(user, action)
    query = {"_id": user["_id"]}
    if action == "verify":
        query["verified"] = False
    elif action == "reset":
        query["password_hash"] = user["password_hash"]
    mongo.db.users.update_one(query, {"$set": {action: credential}, "$push": {"notifications": job}})


def action_filter(user_id, token, action):
    if not ObjectId.is_valid(user_id) or len(token) != 43:
        return None
    return {
        "_id": ObjectId(user_id),
        f"{action}.digest": sha256(token.encode()).hexdigest(),
        f"{action}.expires_at": {"$gt": now_utc()},
    }
