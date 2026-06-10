from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.models import Application
from app import db

bp = Blueprint('applications', __name__, url_prefix='/applications')


@bp.route('/')
def index():
    apps = Application.query.order_by(Application.name).all()
    return render_template('applications/list.html', applications=apps)


@bp.route('/new', methods=['GET', 'POST'])
def new():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()

        if not name:
            flash('Application name is required.', 'danger')
            return render_template('applications/form.html', app=None)

        if Application.query.filter_by(name=name).first():
            flash('An application named "{}" already exists.'.format(name), 'danger')
            return render_template('applications/form.html', app=None)

        obj = Application(name=name, description=description or None)
        db.session.add(obj)
        db.session.commit()
        flash('Application "{}" created.'.format(name), 'success')
        return redirect(url_for('applications.index'))

    return render_template('applications/form.html', app=None)


@bp.route('/<int:app_id>/edit', methods=['GET', 'POST'])
def edit(app_id):
    obj = Application.query.get_or_404(app_id)

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()

        if not name:
            flash('Application name is required.', 'danger')
            return render_template('applications/form.html', app=obj)

        existing = Application.query.filter_by(name=name).first()
        if existing and existing.id != app_id:
            flash('An application named "{}" already exists.'.format(name), 'danger')
            return render_template('applications/form.html', app=obj)

        obj.name = name
        obj.description = description or None
        db.session.commit()
        flash('Application updated.', 'success')
        return redirect(url_for('applications.index'))

    return render_template('applications/form.html', app=obj)


@bp.route('/<int:app_id>/delete', methods=['POST'])
def delete(app_id):
    obj = Application.query.get_or_404(app_id)
    name = obj.name
    db.session.delete(obj)
    db.session.commit()
    flash('Application "{}" and all its checks have been deleted.'.format(name), 'success')
    return redirect(url_for('applications.index'))
