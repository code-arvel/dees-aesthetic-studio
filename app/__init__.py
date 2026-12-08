from zoneinfo import ZoneInfo

from authlib.integrations.flask_client import OAuth
from flask import Flask, abort, g, render_template, request
from flask_wtf.csrf import CSRFError

from app.config import Config
from app.extensions import csrf, mongo


def create_app(config_overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config_overrides is not None:
        app.config.update(config_overrides)
    app.extensions["studio_zone"] = ZoneInfo(app.config["STUDIO_TIME_ZONE"])
    mongo.init_app(app, tz_aware=True, serverSelectionTimeoutMS=5000)

    if app.config["GOOGLE_CLIENT_ID"] and app.config["GOOGLE_CLIENT_SECRET"]:
        oauth = OAuth(app)
        app.extensions["studio_google"] = oauth.register(
            name="google",
            client_id=app.config["GOOGLE_CLIENT_ID"],
            client_secret=app.config["GOOGLE_CLIENT_SECRET"],
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={
                "scope": "openid email profile",
                "code_challenge_method": "S256",
                "default_timeout": 10,
            },
        )

    from app.accounts import load_user
    from app.appointments import studio_time
    from app.cli import register_commands
    from app.routes.admin import admin_bp
    from app.routes.auth import auth_bp
    from app.routes.booking import booking_bp
    from app.routes.lashes import lashes_bp, create_lash
    from app.routes.public import public_bp

    @app.before_request
    def require_session_configuration():
        if request.blueprint in {"auth", "booking", "studio_admin"} and not app.secret_key:
            app.logger.error("SECRET_KEY is required for the booking and account routes")
            abort(503)

    csrf.init_app(app)
    csrf.exempt(create_lash)
    app.before_request(load_user)
    app.jinja_env.filters["studio_time"] = studio_time
    app.jinja_env.globals["google_enabled"] = "studio_google" in app.extensions

    @app.after_request
    def protect_private_responses(response):
        if request.blueprint in {"auth", "booking", "studio_admin"} or (
            g.get("user") and response.mimetype == "text/html"
        ):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "strict-origin"
        return response

    @app.errorhandler(CSRFError)
    def invalid_form(error):
        return render_template(
            "form_error.html",
            heading="This form could not be submitted",
            message="Go back, refresh the page, and try again.",
        ), 400

    for blueprint in (public_bp, lashes_bp, auth_bp, booking_bp, admin_bp):
        app.register_blueprint(blueprint)
    register_commands(app)
    return app
