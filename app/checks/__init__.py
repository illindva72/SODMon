"""
Check engine: base class, plugin registry, and execution helpers.

To add a new check type, create a module under app/checks/ and decorate
the class with @register_check('type_key', 'Display Name').
Then import the module in app/__init__.py so it registers on startup.
"""

# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_CHECK_REGISTRY = {}    # type_key -> {'class': cls, 'display_name': str}


def register_check(type_key, display_name):
    """
    Class decorator that registers a check type into the global registry.

    Usage::

        @register_check('my_check', 'My Check Display Name')
        class MyCheck(BaseCheck):
            ...
    """
    def decorator(cls):
        _CHECK_REGISTRY[type_key] = {
            'class': cls,
            'display_name': display_name,
        }
        return cls
    return decorator


def get_check_types():
    """Return {type_key: display_name} for all registered check types."""
    return {k: v['display_name'] for k, v in _CHECK_REGISTRY.items()}


def get_check_class(type_key):
    """Return the check class for type_key, or None if not registered."""
    entry = _CHECK_REGISTRY.get(type_key)
    return entry['class'] if entry else None


def run_check(check_definition):
    """
    Execute a check and persist the result to the database.

    Returns the saved CheckResult instance.
    """
    from app.models import CheckResult
    from app import db
    from datetime import datetime

    check_class = get_check_class(check_definition.check_type)
    if check_class is None:
        result = CheckResult(
            check_id=check_definition.id,
            status='unknown',
            message='Unregistered check type: {}'.format(check_definition.check_type),
            executed_at=datetime.utcnow()
        )
        db.session.add(result)
        db.session.commit()
        return result

    checker = check_class()
    result = checker.execute(check_definition)
    db.session.add(result)
    db.session.commit()
    return result


# ---------------------------------------------------------------------------
# Base check class
# ---------------------------------------------------------------------------

class BaseCheck(object):
    """
    Abstract base for all check plugins.

    Subclasses must implement :meth:`execute` and may override
    :meth:`get_config_fields` to declare which form fields their
    configuration needs.
    """

    def execute(self, check_definition):
        """
        Run the check and return an **unsaved** CheckResult instance.

        :param check_definition: :class:`app.models.CheckDefinition`
        :returns: :class:`app.models.CheckResult`
        """
        raise NotImplementedError(
            '{} must implement execute()'.format(self.__class__.__name__))

    @classmethod
    def get_config_fields(cls):
        """
        Describe the configuration fields required by this check type.

        Returns a list of field descriptor dicts.  Each dict may contain:

        * ``name``        (str, required) – form field name (used as ``config_<name>``)
        * ``label``       (str, required) – human-readable label
        * ``type``        (str) – 'text' | 'number' | 'select' | 'ssh_host_select' | 'textarea'
        * ``required``    (bool)
        * ``default``     (str)
        * ``options``     (list of (value, label) tuples) – for 'select' type
        * ``help_text``   (str)
        * ``depends_on``  (dict {field_name: required_value}) – show only when condition met
        """
        return []
