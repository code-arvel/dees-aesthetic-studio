import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")
    MONGO_URI = os.getenv("MONGO_URI")
    LASH_ADMIN_TOKEN = os.getenv("LASH_ADMIN_TOKEN")
    BOOKING_URL = os.getenv("BOOKING_URL", "").strip()
