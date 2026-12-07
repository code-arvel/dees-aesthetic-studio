from hmac import compare_digest
from secrets import token_urlsafe

from authlib.integrations.base_client.errors import OAuthError
from bson import ObjectId
from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for
from joserfc.errors import JoseError
from pymongo.errors import DuplicateKeyError
from requests import RequestException
from werkzeug.security import check_password_hash, generate_password_hash

from app.accounts import (
    DUMMY_PASSWORD_HASH, action_email, action_filter, normalized_email, password_is_valid,
    queue_account_email, rate_limit, requires_role, start_session,
)
from app.extensions import mongo
from app.notifications import now_utc, site_url


auth_bp = Blueprint("auth", __name__)


def after_login(user):
    endpoint = "studio_admin.dashboard" if user["role"] == "artist" else "booking.new"
    return redirect(url_for(endpoint))


@auth_bp.route("/sign-in", methods=["GET", "POST"])
def login():
    if g.user:
        return after_login(g.user)
    email = request.form.get("email", "").strip()
    if request.method == "POST":
        normalized = normalized_email(email)
        rate_limit("sign-in", normalized, account_limit=12, ip_limit=60)
        password = request.form.get("password", "")
        user = mongo.db.users.find_one({"email": normalized}) if normalized else None
        password_hash = (user or {}).get("password_hash") or DUMMY_PASSWORD_HASH
        if len(password) <= 128 and check_password_hash(password_hash, password) and (user or {}).get("password_hash"):
            start_session(user)
            return after_login(user)
        return render_template("auth/form.html", mode="login", email=email,
                               error="Check your email and password and try again."), 400
    return render_template("auth/form.html", mode="login")


@auth_bp.route("/sign-up", methods=["GET", "POST"])
def register():
    if g.user:
        return after_login(g.user)
    if request.method == "GET":
        return render_template("auth/form.html", mode="register")

    email = request.form.get("email", "").strip()
    name = request.form.get("name", "").strip()
    password = request.form.get("password", "")
    normalized = normalized_email(email)
    rate_limit("register", normalized)
    if not (1 <= len(name) <= 100 and normalized and password_is_valid(password)):
        return render_template("auth/form.html", mode="register", email=email, name=name,
                               error="Enter your name, a valid email, and a password of 12 to 128 characters."), 400

    user = {
        "_id": ObjectId(), "name": name, "email": normalized,
        "password_hash": generate_password_hash(password), "role": "customer",
        "verified": False, "session_version": 0, "created_at": now_utc(),
    }
    user["verify"], job = action_email(user, "verify")
    user["notifications"] = [job]
    try:
        mongo.db.users.insert_one(user)
    except DuplicateKeyError:
        pass
    flash("If this address can be registered, we’ll send a verification link.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.post("/sign-out")
def logout():
    session.clear()
    return redirect(url_for("public.home"))


@auth_bp.get("/verify-email")
@requires_role("customer")
def verify_notice():
    if g.user["verified"]:
        return redirect(url_for("booking.new"))
    return render_template("auth/verify.html")


@auth_bp.post("/verify-email/resend")
@requires_role("customer")
def resend_verification():
    if not g.user["verified"]:
        rate_limit("verify", g.user["email"], account_limit=3)
        queue_account_email(g.user, "verify")
        flash("We’ll send a new verification link.", "success")
    return redirect(url_for("auth.verify_notice"))


@auth_bp.route("/verify-email/<user_id>/<token>", methods=["GET", "POST"])
def verify_email(user_id, token):
    query = action_filter(user_id, token, "verify")
    if not query or not mongo.db.users.find_one(query, {"_id": 1}):
        return invalid_link("This verification link has expired or has already been used. Sign in to request another.")
    if request.method == "POST":
        result = mongo.db.users.update_one(query, {
            "$set": {"verified": True}, "$unset": {"verify": ""},
        })
        if not result.modified_count:
            return invalid_link("This verification link has expired or has already been used.")
        flash("Your email is verified.", "success")
        return redirect(url_for("booking.new" if g.user and str(g.user["_id"]) == user_id else "auth.login"))
    return render_template("auth/form.html", mode="verify")


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        email = normalized_email(request.form.get("email", ""))
        rate_limit("reset", email, account_limit=3)
        user = mongo.db.users.find_one({"email": email, "password_hash": {"$exists": True}}) if email else None
        if user:
            queue_account_email(user, "reset")
        flash("If there’s a password account for this email, we’ll send a reset link.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/form.html", mode="forgot")


@auth_bp.route("/reset-password/<user_id>/<token>", methods=["GET", "POST"])
def reset_email(user_id, token):
    query = action_filter(user_id, token, "reset")
    if not query or not mongo.db.users.find_one(query, {"_id": 1}):
        return invalid_link("This password reset link has expired or has already been used.")
    if request.method == "GET":
        return render_template("auth/form.html", mode="reset")

    password = request.form.get("password", "")
    if not password_is_valid(password):
        return render_template("auth/form.html", mode="reset",
                               error="Enter a password of 12 to 128 characters."), 400
    result = mongo.db.users.update_one(query, {
        "$set": {"password_hash": generate_password_hash(password)},
        "$unset": {"reset": ""},
        "$inc": {"session_version": 1},
    })
    if not result.modified_count:
        return invalid_link("This password reset link has expired or has already been used.")
    session.clear()
    flash("Your password has been updated.", "success")
    return redirect(url_for("auth.login"))


def invalid_link(message):
    return render_template("form_error.html", heading="This link can’t be used", message=message,
                           action=url_for("auth.login"), label="Sign in"), 400


@auth_bp.post("/auth/google")
def google_login():
    if g.user:
        return after_login(g.user)
    return start_google("sign-in")


@auth_bp.post("/auth/google/link")
@requires_role("customer", verified=True)
def google_link():
    if g.user.get("google_sub"):
        return redirect(url_for("booking.mine"))
    return start_google("link")


def start_google(purpose):
    google = current_app.extensions.get("studio_google")
    if google is None:
        abort(404)
    rate_limit("google")
    state = token_urlsafe(24)
    session["google_state"] = state
    session["google_purpose"] = purpose
    session["google_link_user"] = str(g.user["_id"]) if purpose == "link" else None
    try:
        return google.authorize_redirect(site_url("auth.google_callback"), state=state)
    except (OAuthError, RequestException):
        return google_problem("Google sign-in could not start. Please try again.", purpose)


@auth_bp.get("/auth/google/callback")
def google_callback():
    google = current_app.extensions.get("studio_google")
    if google is None:
        abort(404)
    expected_state = session.get("google_state")
    supplied_state = request.args.get("state", "")
    if not expected_state or not compare_digest(expected_state.encode(), supplied_state.encode()):
        return google_problem("Start Google sign-in again to continue.", None)
    session.pop("google_state", None)
    purpose = session.pop("google_purpose", None)
    link_user = session.pop("google_link_user", None)
    if purpose not in ("sign-in", "link"):
        return google_problem("Start Google sign-in again to continue.", purpose)
    try:
        token = google.authorize_access_token(timeout=10)
    except (OAuthError, JoseError, RequestException, ValueError):
        return google_problem("Google sign-in could not be completed. Please try again.", purpose)

    identity = token.get("userinfo") or {}
    subject = identity.get("sub")
    email = normalized_email(identity.get("email") or "")
    if not subject or not email or identity.get("email_verified") is not True:
        return google_problem("Use a Google account with a verified email address.", purpose)

    rate_limit("google-callback")
    if purpose == "link":
        return link_google_identity(subject, email, link_user)
    if g.user:
        return after_login(g.user)
    user = mongo.db.users.find_one({"google_sub": subject})
    if not user:
        if mongo.db.users.find_one({"email": email}, {"_id": 1}):
            return google_problem("Sign in with your password, then connect Google from My appointments.", purpose)
        # Google is authoritative for Gmail and managed Workspace addresses.
        verified = email.endswith("@gmail.com") or bool(identity.get("hd"))
        user = {
            "_id": ObjectId(), "email": email, "name": (identity.get("name") or email)[:100],
            "google_sub": subject, "role": "customer", "verified": verified,
            "session_version": 0, "created_at": now_utc(),
        }
        if not verified:
            user["verify"], job = action_email(user, "verify")
            user["notifications"] = [job]
        try:
            mongo.db.users.insert_one(user)
        except DuplicateKeyError:
            return google_problem("This Google account could not be connected. Sign in and try again.", purpose)
    start_session(user)
    return after_login(user)


def link_google_identity(subject, email, link_user):
    if (
        not g.user or g.user["role"] != "customer" or not g.user["verified"]
        or str(g.user["_id"]) != link_user or g.user["email"] != email
    ):
        return google_problem("Choose the Google account with the same email as your Lash Studio account.", "link")
    try:
        linked = mongo.db.users.update_one(
            {"_id": g.user["_id"], "google_sub": {"$exists": False}},
            {"$set": {"google_sub": subject}},
        )
    except DuplicateKeyError:
        return google_problem("This Google account is already connected.", "link")
    if not linked.modified_count:
        return google_problem("A Google account is already connected to this profile.", "link")
    flash("Google is connected to your account.", "success")
    return redirect(url_for("booking.mine"))


def google_problem(message, purpose):
    flash(message, "error")
    endpoint = "booking.mine" if purpose == "link" and g.user else "auth.login"
    return redirect(url_for(endpoint))
