
import os

class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', 'change-this-secret')

    if os.path.isdir('/var/data'):
        SQLALCHEMY_DATABASE_URI = 'sqlite:////var/data/storewise.db'
    else:
        BASE_DIR = os.path.abspath(os.path.dirname(__file__))
        SQLALCHEMY_DATABASE_URI = (
            'sqlite:///' + os.path.join(BASE_DIR, 'instance', 'storewise.db')
        )

    SQLALCHEMY_TRACK_MODIFICATIONS = False
