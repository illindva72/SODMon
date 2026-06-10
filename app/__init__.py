from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from config import Config

db = SQLAlchemy()


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)

    # Register blueprints
    from app.routes.dashboard import bp as dashboard_bp
    from app.routes.applications import bp as applications_bp
    from app.routes.checks import bp as checks_bp
    from app.routes.hosts import bp as hosts_bp
    from app.routes.history import bp as history_bp

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(applications_bp)
    app.register_blueprint(checks_bp)
    app.register_blueprint(hosts_bp)
    app.register_blueprint(history_bp)

    with app.app_context():
        db.create_all()
        # Import check plugins so they self-register into the registry
        import app.checks.log_pattern   # noqa: F401
        import app.checks.process_check  # noqa: F401

    return app
