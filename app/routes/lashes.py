from flask import Blueprint
from app.extensions import mongo



lashes_bp = Blueprint('lashes', __name__)


@lashes_bp.route('/lashes', methods=["GET"])
def lashes():
    db_collection = mongo.db.lash_styles

    available_lashes = db_collection.find({'active': True})
    
    lashes_list = []

    for lash in available_lashes:
        lash['_id'] = str(lash['_id'])
        lashes_list.append(lash)

    return {
        'lashes': lashes_list,
    }, 200
