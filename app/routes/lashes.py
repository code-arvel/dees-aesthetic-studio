from hmac import compare_digest

from flask import Blueprint, current_app, render_template, request
from pymongo.errors import PyMongoError

from app.extensions import mongo


lashes_bp = Blueprint("lashes", __name__)


def active_lashes():
    return list(mongo.db.lash_styles.find({"active": True}))


@lashes_bp.errorhandler(PyMongoError)
def handle_database_error(error):
    current_app.logger.error(
        "Lash database operation failed for %s", request.endpoint, exc_info=error
    )
    if request.endpoint == "lashes.get_lashes":
        return render_template("lashes.html", catalog_unavailable=True), 503

    return {"error": "Lash styles are temporarily unavailable"}, 503


@lashes_bp.get("/lashes")
def get_lashes():
    return render_template("lashes.html", lashes=active_lashes())


@lashes_bp.get("/api/lashes")
def list_lashes():
    return {"lashes": [{**lash, "_id": str(lash["_id"])} for lash in active_lashes()]}


@lashes_bp.post("/api/lashes")
def create_lash():
    admin_token = current_app.config["LASH_ADMIN_TOKEN"]
    if not admin_token:
        return {"error": "Lash creation is unavailable"}, 503

    authorization = request.headers.get("Authorization", "").split()
    if (
        len(authorization) != 2
        or authorization[0].lower() != "bearer"
        or not compare_digest(authorization[1].encode(), admin_token.encode())
    ):
        return {"error": "Admin bearer token required"}, 401, {"WWW-Authenticate": "Bearer"}

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Request body must be a JSON object"}, 400

    lash_name = data.get("name")
    lash_description = data.get("description")
    lash_status = data.get("active")

    if not isinstance(lash_name, str):
        return {
            "error": "Lash name must be a string"
        }, 400

    if not lash_name.strip():
        return {
            "error": "Lash name cannot be empty"
        }, 400

    if not isinstance(lash_description, str):
        return {
            "error": "Lash description must be a string"
        }, 400

    if not lash_description.strip():
        return {
            "error": "Lash description cannot be empty"
        }, 400

    if not isinstance(lash_status, bool):
        return {
            "error": "Active must be a boolean"
        }, 400

    new_lash = {
        "name": lash_name.strip(),
        "description": lash_description.strip(),
        "active": lash_status
    }

    result = mongo.db.lash_styles.insert_one(new_lash)
    return {
        "message": "Lash created successfully",
        "lash": {**new_lash, "_id": str(result.inserted_id)},
    }, 201
