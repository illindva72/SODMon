import json
from datetime import datetime
from app import db


class Application(db.Model):
    """A business application grouping related health checks."""
    __tablename__ = 'application'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    checks = db.relationship(
        'CheckDefinition',
        backref='application',
        lazy=True,
        cascade='all, delete-orphan'
    )

    def __repr__(self):
        return '<Application {}>'.format(self.name)


class SSHHost(db.Model):
    """Stored SSH connection configuration for remote checks."""
    __tablename__ = 'ssh_host'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    hostname = db.Column(db.String(255), nullable=False)
    port = db.Column(db.Integer, default=22)
    username = db.Column(db.String(100), nullable=False)
    # auth_type: 'key' (recommended) or 'password'
    auth_type = db.Column(db.String(20), nullable=False, default='key')
    key_path = db.Column(db.String(500))
    # NOTE: password stored as plaintext - only use on secured internal systems
    password = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return '<SSHHost {} @ {}>'.format(self.name, self.hostname)


class CheckDefinition(db.Model):
    """
    Configuration for a single health check.
    config_json holds type-specific parameters as a JSON string.
    """
    __tablename__ = 'check_definition'

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(
        db.Integer, db.ForeignKey('application.id', ondelete='CASCADE'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    check_type = db.Column(db.String(50), nullable=False)
    config_json = db.Column(db.Text, nullable=False, default='{}')
    enabled = db.Column(db.Boolean, default=True, nullable=False)
    # interval_seconds is informational (used by the cron/scheduler)
    interval_seconds = db.Column(db.Integer, default=300)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    results = db.relationship(
        'CheckResult',
        backref='check',
        lazy='dynamic',
        cascade='all, delete-orphan',
        order_by='CheckResult.executed_at.desc()'
    )

    @property
    def config(self):
        try:
            return json.loads(self.config_json or '{}')
        except (ValueError, TypeError):
            return {}

    @config.setter
    def config(self, value):
        self.config_json = json.dumps(value)

    @property
    def latest_result(self):
        return self.results.first()

    def __repr__(self):
        return '<CheckDefinition [{}] {}>'.format(self.check_type, self.name)


class CheckResult(db.Model):
    """
    Result of a single check execution.
    One row per run; used for daily status tracking and monthly stats.
    """
    __tablename__ = 'check_result'

    id = db.Column(db.Integer, primary_key=True)
    check_id = db.Column(
        db.Integer, db.ForeignKey('check_definition.id', ondelete='CASCADE'), nullable=False)
    # status values: 'ok', 'warning', 'critical', 'unknown'
    status = db.Column(db.String(20), nullable=False, default='unknown')
    message = db.Column(db.Text)
    details_json = db.Column(db.Text)
    executed_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)

    @property
    def details(self):
        try:
            return json.loads(self.details_json or '{}')
        except (ValueError, TypeError):
            return {}

    @details.setter
    def details(self, value):
        self.details_json = json.dumps(value)

    @property
    def status_class(self):
        """Bootstrap badge/alert context class."""
        return {
            'ok': 'success',
            'warning': 'warning',
            'critical': 'danger',
            'unknown': 'secondary',
        }.get(self.status, 'secondary')

    @property
    def status_icon(self):
        return {
            'ok': '&#10003;',
            'warning': '&#9888;',
            'critical': '&#10007;',
            'unknown': '&#63;',
        }.get(self.status, '&#63;')

    @property
    def executed_at_local(self):
        return self.executed_at.strftime('%Y-%m-%d %H:%M:%S') if self.executed_at else '—'

    def __repr__(self):
        return '<CheckResult check={} status={} at={}>'.format(
            self.check_id, self.status, self.executed_at)
