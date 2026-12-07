from flask import current_app

from app.extensions import mongo


def ensure_indexes():
    if current_app.extensions.get("studio_indexes_ready"):
        return

    mongo.db.users.create_index("email", unique=True)
    mongo.db.users.create_index("google_sub", unique=True, sparse=True)
    mongo.db.users.create_index("role", unique=True, partialFilterExpression={"role": "artist"})
    mongo.db.auth_limits.create_index("expires_at", expireAfterSeconds=0)
    mongo.db.appointments.create_index("reserved_units", unique=True, sparse=True)
    mongo.db.appointments.create_index([("studio_day", 1), ("status", 1)])
    mongo.db.appointments.create_index([("status", 1), ("expires_at", 1)])
    mongo.db.appointments.create_index([("customer_id", 1), ("start_at", -1)])
    for collection in (mongo.db.users, mongo.db.appointments):
        collection.create_index([("notifications.state", 1), ("notifications.next_attempt", 1)])

    current_app.extensions["studio_indexes_ready"] = True
