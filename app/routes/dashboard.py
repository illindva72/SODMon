from flask import Blueprint, render_template, jsonify, request
from app.models import Application, CheckDefinition, CheckResult
from app.checks import run_check
from app import db
from datetime import datetime

bp = Blueprint('dashboard', __name__)


@bp.route('/')
def index():
    applications = Application.query.order_by(Application.name).all()

    app_data = []
    total = ok_cnt = warning_cnt = critical_cnt = unknown_cnt = 0
    overall_status = 'ok'

    for app in applications:
        enabled_checks = [c for c in app.checks if c.enabled]
        if not enabled_checks:
            continue

        app_status = 'ok'
        check_rows = []

        for check in enabled_checks:
            latest = check.latest_result
            status = latest.status if latest else 'unknown'

            check_rows.append({'check': check, 'result': latest})

            total += 1
            if status == 'ok':
                ok_cnt += 1
            elif status == 'warning':
                warning_cnt += 1
                if app_status == 'ok':
                    app_status = 'warning'
            elif status == 'critical':
                critical_cnt += 1
                app_status = 'critical'
            else:
                unknown_cnt += 1
                if app_status == 'ok':
                    app_status = 'unknown'

        app_data.append({
            'application': app,
            'checks': check_rows,
            'status': app_status,
        })

        if app_status == 'critical':
            overall_status = 'critical'
        elif app_status == 'warning' and overall_status not in ('critical',):
            overall_status = 'warning'
        elif app_status == 'unknown' and overall_status == 'ok':
            overall_status = 'unknown'

    return render_template(
        'dashboard.html',
        app_data=app_data,
        overall_status=overall_status,
        total=total,
        ok_cnt=ok_cnt,
        warning_cnt=warning_cnt,
        critical_cnt=critical_cnt,
        unknown_cnt=unknown_cnt,
        now=datetime.utcnow(),
    )


@bp.route('/run-all', methods=['POST'])
def run_all():
    """Run all enabled checks and return JSON summary."""
    checks = CheckDefinition.query.filter_by(enabled=True).all()
    results = []
    for check in checks:
        r = run_check(check)
        results.append({'id': check.id, 'name': check.name, 'status': r.status,
                        'message': r.message})
    return jsonify({'count': len(results), 'results': results})


@bp.route('/run/<int:check_id>', methods=['POST'])
def run_single(check_id):
    """Run a specific check and return JSON result."""
    check = CheckDefinition.query.get_or_404(check_id)
    r = run_check(check)
    return jsonify({
        'status': r.status,
        'message': r.message,
        'executed_at': r.executed_at.strftime('%Y-%m-%d %H:%M:%S'),
        'status_class': r.status_class,
    })
