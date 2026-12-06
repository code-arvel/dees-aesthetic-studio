from flask import Flask
from app.config import Config
from app.extensions import mongo



def create_app(config_overrides=None):
    app = Flask(__name__)

    app.config.from_object(Config)
    if config_overrides is not None:
        app.config.update(config_overrides)
    mongo.init_app(app)


    from app.routes.public import public_bp
    app.register_blueprint(public_bp)

    from app.routes.lashes import lashes_bp
    app.register_blueprint(lashes_bp)


    return app
