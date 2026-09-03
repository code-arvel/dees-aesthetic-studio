from flask import Flask
from app.config import Config
from app.extensions import mongo



def create_app():
    app = Flask(__name__)

    app.config.from_object(Config)
    mongo.init_app(app)

    from app.routes.public import public_bp
    app.register_blueprint(public_bp)

    return app

