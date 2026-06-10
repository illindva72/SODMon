from flask import Blueprint, render_template, request
from app.models import Application, CheckDefinition, CheckResult
from datetime import datetime

bp = Blueprint('history', __name__, url_prefix='/history')


@bp.route('/')
def index():
    today = datetime.utcnow()
    year = _safe_int(request.args.get('year'), today.year)
    month = _safe_int(request.args.get('month'), today.month)

    # clamp
    month = max(1, min(12, month))

    start = datetime(year, month, 1)
    end = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)

    checks = (CheckDefinition.query
              .join(Application)
              .order_by(Application.name, CheckDefinition.name)
              .all())

    stats = []
    for check in checks:
        rows = (CheckResult.query
                .filter(CheckResult.check_id == check.id,
                        CheckResult.executed_at >= start,
                        CheckResult.executed_at < end)
                .all())
        if not rows:
            continue
        total = len(rows)
        ok = sum(1 for r in rows if r.status == 'ok')
        warn = sum(1 for r in rows if r.status == 'warning')
        crit = sum(1 for r in rows if r.status == 'critical')
        unk = sum(1 for r in rows if r.status == 'unknown')
        stats.append({
            'check': check,
            'total': total,
            'ok': ok, 'warning': warn, 'critical': crit, 'unknown': unk,
            'ok_pct': round(ok / total * 100, 1),
            'warn_pct': round(warn / total * 100, 1),
            'crit_pct': round(crit / total * 100, 1),
        })

    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)

    return render_template(
        'history/index.html',
        stats=stats,
        year=year, month=month,
        month_name=start.strftime('%B %Y'),
        prev_year=prev_year, prev_month=prev_month,
        next_year=next_year, next_month=next_month,
    )


@bp.route('/check/<int:check_id>')
def check_detail(check_id):
    check = CheckDefinition.query.get_or_404(check_id)
    results = (CheckResult.query
               .filter_by(check_id=check_id)
               .order_by(CheckResult.executed_at.desc())
               .limit(200)
               .all())
    return render_template('history/check_detail.html', check=check, results=results)


def _safe_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
