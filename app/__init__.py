from flask import Flask
from config import Config
from .models import db
import os

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    os.makedirs(app.instance_path, exist_ok=True)
    db.init_app(app)
    with app.app_context():
        db.create_all()
    from .routes import main
    app.register_blueprint(main)
    return app
