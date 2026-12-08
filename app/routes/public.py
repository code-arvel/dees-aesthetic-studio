from flask import Blueprint, abort, render_template
from app.catalog import CATALOG, PRODUCTS


public_bp = Blueprint('public', __name__)

@public_bp.route('/')
def home():
    return render_template("home.html")


@public_bp.get('/shop')
def shop():
    return render_template("shop.html", products=PRODUCTS, catalog=CATALOG)


@public_bp.get('/shop/<product_id>')
def product(product_id):
    selected = CATALOG.get(product_id)
    if selected is None:
        abort(404)
    related = [item for item in CATALOG.values() if item['id'] != product_id][:3]
    return render_template("product.html", product=selected, related=related, catalog=CATALOG)


