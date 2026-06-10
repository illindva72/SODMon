from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from app.models import SSHHost
from app import db

bp = Blueprint('hosts', __name__, url_prefix='/hosts')


@bp.route('/')
def index():
    hosts = SSHHost.query.order_by(SSHHost.name).all()
    return render_template('hosts/list.html', hosts=hosts)


@bp.route('/new', methods=['GET', 'POST'])
def new():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        hostname = request.form.get('hostname', '').strip()
        port = _safe_int(request.form.get('port'), 22)
        username = request.form.get('username', '').strip()
        auth_type = request.form.get('auth_type', 'key')
        key_path = request.form.get('key_path', '').strip() or None
        password = request.form.get('password', '').strip() or None

        errors = _validate(name, hostname, username, auth_type, key_path, password)
        if errors:
            for e in errors:
                flash(e, 'danger')
            return render_template('hosts/form.html', host=None)

        if SSHHost.query.filter_by(name=name).first():
            flash('A host named "{}" already exists.'.format(name), 'danger')
            return render_template('hosts/form.html', host=None)

        obj = SSHHost(name=name, hostname=hostname, port=port,
                      username=username, auth_type=auth_type,
                      key_path=key_path, password=password)
        db.session.add(obj)
        db.session.commit()
        flash('SSH Host "{}" added.'.format(name), 'success')
        return redirect(url_for('hosts.index'))

    return render_template('hosts/form.html', host=None)


@bp.route('/<int:host_id>/edit', methods=['GET', 'POST'])
def edit(host_id):
    obj = SSHHost.query.get_or_404(host_id)

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        hostname = request.form.get('hostname', '').strip()
        port = _safe_int(request.form.get('port'), 22)
        username = request.form.get('username', '').strip()
        auth_type = request.form.get('auth_type', 'key')
        key_path = request.form.get('key_path', '').strip() or None
        new_password = request.form.get('password', '').strip() or None

        errors = _validate(name, hostname, username, auth_type, key_path,
                           new_password or obj.password)
        if errors:
            for e in errors:
                flash(e, 'danger')
            return render_template('hosts/form.html', host=obj)

        existing = SSHHost.query.filter_by(name=name).first()
        if existing and existing.id != host_id:
            flash('A host named "{}" already exists.'.format(name), 'danger')
            return render_template('hosts/form.html', host=obj)

        obj.name = name
        obj.hostname = hostname
        obj.port = port
        obj.username = username
        obj.auth_type = auth_type
        obj.key_path = key_path
        if new_password:
            obj.password = new_password

        db.session.commit()
        flash('SSH Host updated.', 'success')
        return redirect(url_for('hosts.index'))

    return render_template('hosts/form.html', host=obj)


@bp.route('/<int:host_id>/delete', methods=['POST'])
def delete(host_id):
    obj = SSHHost.query.get_or_404(host_id)
    name = obj.name
    db.session.delete(obj)
    db.session.commit()
    flash('SSH Host "{}" deleted.'.format(name), 'success')
    return redirect(url_for('hosts.index'))


@bp.route('/<int:host_id>/test', methods=['POST'])
def test_connection(host_id):
    """Quick SSH connectivity test; returns JSON."""
    obj = SSHHost.query.get_or_404(host_id)
    try:
        import paramiko
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        kwargs = {
            'hostname': obj.hostname,
            'port': obj.port or 22,
            'username': obj.username,
            'timeout': 10,
        }
        if obj.auth_type == 'key' and obj.key_path:
            kwargs['key_filename'] = obj.key_path
        elif obj.auth_type == 'password' and obj.password:
            kwargs['password'] = obj.password

        client.connect(**kwargs)
        _, stdout, _ = client.exec_command('echo SODMon_OK', timeout=10)
        out = stdout.read().decode().strip()
        client.close()
        return jsonify({'status': 'ok', 'message': 'Connection successful – {}'.format(out)})
    except Exception as exc:
        return jsonify({'status': 'error', 'message': str(exc)})


# -----------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------

def _safe_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _validate(name, hostname, username, auth_type, key_path, password):
    errors = []
    if not name:
        errors.append('Host alias name is required.')
    if not hostname:
        errors.append('Hostname / IP is required.')
    if not username:
        errors.append('Username is required.')
    if auth_type == 'key' and not key_path:
        errors.append('Key path is required when using key-based authentication.')
    if auth_type == 'password' and not password:
        errors.append('Password is required when using password authentication.')
    return errors
