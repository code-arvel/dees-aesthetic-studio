import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")
    MONGO_URI = os.getenv("MONGO_URI")
    LASH_ADMIN_TOKEN = os.getenv("LASH_ADMIN_TOKEN")
    APP_BASE_URL = os.getenv("APP_BASE_URL", "http://127.0.0.1:5000").rstrip("/")
    SESSION_COOKIE_SECURE = APP_BASE_URL.startswith("https://")
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    MAX_CONTENT_LENGTH = 64 * 1024
    STUDIO_TIME_ZONE = os.getenv("STUDIO_TIME_ZONE", "Africa/Lagos")
    STUDIO_CONTACT_EMAIL = os.getenv("STUDIO_CONTACT_EMAIL", "")
    STUDIO_NOTIFICATION_EMAIL = os.getenv("STUDIO_NOTIFICATION_EMAIL", "")
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
    RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
    MAIL_FROM = os.getenv("MAIL_FROM", "")
