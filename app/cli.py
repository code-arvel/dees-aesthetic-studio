from urllib.parse import urlsplit

import click
from pymongo.errors import DuplicateKeyError
from werkzeug.security import generate_password_hash

from app.accounts import normalized_email, password_is_valid
from app.appointments import expire_pending
from app.database import ensure_indexes
from app.extensions import mongo
from app.notifications import deliver_due_emails, now_utc


def register_commands(app):
    @app.cli.command("studio-init")
    def initialize_studio():
        """Create the indexes required for accounts, bookings, and background jobs."""
        ensure_indexes()
        click.echo("Studio indexes are ready.")

    @app.cli.command("create-artist")
    @click.option("--email", required=True)
    @click.option("--name", required=True)
    @click.password_option()
    def create_artist(email, name, password):
        """Create the studio's private artist account."""
        email = normalized_email(email)
        name = name.strip()
        if not email or not 1 <= len(name) <= 100 or not password_is_valid(password):
            raise click.ClickException("Enter a name, a valid email, and a password of 12 to 128 characters.")
        ensure_indexes()
        try:
            mongo.db.users.insert_one({
                "name": name,
                "email": email,
                "password_hash": generate_password_hash(password),
                "role": "artist",
                "verified": True,
                "session_version": 0,
                "created_at": now_utc(),
            })
        except DuplicateKeyError as error:
            raise click.ClickException("An artist account or an account with this email already exists.") from error
        click.echo("Artist account created.")

    @app.cli.command("process-studio-jobs")
    def process_studio_jobs():
        """Expire unanswered bookings and send due emails. Run once per minute."""
        ensure_indexes()
        expired = expire_pending(now_utc())
        attempted = deliver_due_emails()
        if expired or attempted:
            click.echo(f"Expired requests: {expired}. Email deliveries attempted: {attempted}.")

    @app.cli.command("studio-check")
    def check_studio():
        """Check production settings and MongoDB before the staging walkthrough."""
        required = (
            "SECRET_KEY", "APP_BASE_URL", "STUDIO_CONTACT_EMAIL", "STUDIO_NOTIFICATION_EMAIL",
            "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "RESEND_API_KEY", "MAIL_FROM",
        )
        missing = [key for key in required if not app.config[key]]
        if missing:
            raise click.ClickException("Set these environment variables: " + ", ".join(missing))
        base_url = urlsplit(app.config["APP_BASE_URL"])
        if base_url.scheme != "https" or not base_url.hostname or base_url.username or base_url.path:
            raise click.ClickException("APP_BASE_URL must be the public HTTPS origin.")
        if len(app.config["SECRET_KEY"]) < 32:
            raise click.ClickException("Generate a new SECRET_KEY of at least 32 characters.")
        for key in ("STUDIO_CONTACT_EMAIL", "STUDIO_NOTIFICATION_EMAIL"):
            if not normalized_email(app.config[key]):
                raise click.ClickException(f"{key} must be a valid email address.")
        mongo.db.command("ping")
        ensure_indexes()
        if not mongo.db.users.find_one({"role": "artist"}, {"_id": 1}):
            raise click.ClickException("Create the artist account before staging.")
        click.echo("Production settings and MongoDB passed. Verify Google and email in a staging walkthrough.")
