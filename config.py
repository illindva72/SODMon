import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config(object):
    SECRET_KEY = os.environ.get('SODMON_SECRET_KEY', 'change-me-in-production-use-env-var')
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        'DATABASE_URL',
        'sqlite:///' + os.path.join(BASE_DIR, 'sodmon.db')
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    CHECK_TIMEOUT = int(os.environ.get('CHECK_TIMEOUT', '30'))   # seconds per check
    APP_NAME = 'SODMon'
    APP_VERSION = '1.0.0'
