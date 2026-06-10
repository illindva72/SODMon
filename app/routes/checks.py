import json
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from app.models import Application, SSHHost, CheckDefinition, CheckResult
from app.checks import get_check_types, get_check_class
from app import db

bp = Blueprint('checks', __name__, url_prefix='/checks')


# -----------------------------------------------------------------------
# List
# -----------------------------------------------------------------------

@bp.route('/')
def index():
    checks = (CheckDefinition.query
              .join(Application)
              .order_by(Application.name, CheckDefinition.name)
              .all())
    return render_template('checks/list.html', checks=checks)


# -----------------------------------------------------------------------
# New
# -----------------------------------------------------------------------

@bp.route('/new', methods=['GET', 'POST'])
def new():
    applications = Application.query.order_by(Application.name).all()
    ssh_hosts = SSHHost.query.order_by(SSHHost.name).all()
    check_types = get_check_types()
    fields_json = _build_fields_json()

    if request.method == 'POST':
        application_id = request.form.get('application_id', '').strip()
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        check_type = request.form.get('check_type', '').strip()
        enabled = request.form.get('enabled') == 'on'
        interval = _safe_int(request.form.get('interval_seconds'), 300)

        if not application_id or not name or not check_type:
            flash('Application, name, and check type are required.', 'danger')
            return render_template(
                'checks/form.html', check=None,
                applications=applications, ssh_hosts=ssh_hosts,
                check_types=check_types, fields_json=fields_json)

        config = _config_from_form(check_type, request.form)

        obj = CheckDefinition(
            application_id=int(application_id),
            name=name,
            description=description or None,
            check_type=check_type,
            config_json=json.dumps(config),
            enabled=enabled,
            interval_seconds=interval,
        )
        db.session.add(obj)
        db.session.commit()
        flash('Check "{}" created.'.format(name), 'success')
        return redirect(url_for('checks.index'))

    return render_template(
        'checks/form.html', check=None,
        applications=applications, ssh_hosts=ssh_hosts,
        check_types=check_types, fields_json=fields_json)


# -----------------------------------------------------------------------
# Edit
# -----------------------------------------------------------------------

@bp.route('/<int:check_id>/edit', methods=['GET', 'POST'])
def edit(check_id):
    obj = CheckDefinition.query.get_or_404(check_id)
    applications = Application.query.order_by(Application.name).all()
    ssh_hosts = SSHHost.query.order_by(SSHHost.name).all()
    check_types = get_check_types()
    fields_json = _build_fields_json()

    if request.method == 'POST':
        obj.application_id = int(request.form.get('application_id', obj.application_id))
        obj.name = request.form.get('name', '').strip() or obj.name
        obj.description = request.form.get('description', '').strip() or None
        obj.check_type = request.form.get('check_type', obj.check_type).strip()
        obj.enabled = request.form.get('enabled') == 'on'
        obj.interval_seconds = _safe_int(request.form.get('interval_seconds'), 300)

        config = _config_from_form(obj.check_type, request.form)
        obj.config_json = json.dumps(config)

        db.session.commit()
        flash('Check "{}" updated.'.format(obj.name), 'success')
        return redirect(url_for('checks.index'))

    return render_template(
        'checks/form.html', check=obj,
        applications=applications, ssh_hosts=ssh_hosts,
        check_types=check_types, fields_json=fields_json)


# -----------------------------------------------------------------------
# Delete / Toggle
# -----------------------------------------------------------------------

@bp.route('/<int:check_id>/delete', methods=['POST'])
def delete(check_id):
    obj = CheckDefinition.query.get_or_404(check_id)
    name = obj.name
    db.session.delete(obj)
    db.session.commit()
    flash('Check "{}" deleted.'.format(name), 'success')
    return redirect(url_for('checks.index'))


@bp.route('/<int:check_id>/toggle', methods=['POST'])
def toggle(check_id):
    obj = CheckDefinition.query.get_or_404(check_id)
    obj.enabled = not obj.enabled
    db.session.commit()
    return jsonify({'enabled': obj.enabled})


# -----------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------

def _config_from_form(check_type, form):
    """Extract config_ prefixed fields for the given check type from the form."""
    cls = get_check_class(check_type)
    if cls is None:
        return {}
    config = {}
    for field in cls.get_config_fields():
        key = 'config_{}'.format(field['name'])
        value = form.get(key, '').strip()
        if value:
            config[field['name']] = value
    return config


def _build_fields_json():
    """Serialise all registered check type field descriptors to JSON for the JS form builder."""
    result = {}
    for type_key, display_name in get_check_types().items():
        cls = get_check_class(type_key)
        if cls:
            result[type_key] = cls.get_config_fields()
    return json.dumps(result)


def _safe_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
