from app import create_app
import click

app = create_app()


@app.cli.command('run-checks')
@click.option('--app-id', default=None, type=int, help='Run checks only for a specific application ID')
def run_checks_command(app_id):
    """Run all enabled checks (suitable for cron scheduling)."""
    from app.models import CheckDefinition
    from app.checks import run_check
    from app import db
    import datetime

    query = CheckDefinition.query.filter_by(enabled=True)
    if app_id:
        query = query.filter_by(application_id=app_id)

    checks = query.all()
    click.echo('[{}] Running {} enabled check(s)...'.format(
        datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'), len(checks)))

    ok = warning = critical = unknown = 0
    for check in checks:
        result = run_check(check)
        db.session.add(result)
        db.session.flush()
        status = result.status
        if status == 'ok':
            ok += 1
        elif status == 'warning':
            warning += 1
        elif status == 'critical':
            critical += 1
        else:
            unknown += 1
        click.echo('  [{status}] {name}: {message}'.format(
            status=status.upper().ljust(8),
            name=check.name,
            message=result.message or ''))

    db.session.commit()
    click.echo('Done. OK={} WARNING={} CRITICAL={} UNKNOWN={}'.format(
        ok, warning, critical, unknown))


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)
