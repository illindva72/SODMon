"""
Log Pattern Check
-----------------
Reads the last N lines of a log file (local or remote via SSH) and evaluates
whether a given pattern (plain text or regex) is present or absent.

Status logic
~~~~~~~~~~~~
Pattern type        | Pattern found? | Reported status
contains            | yes            | status_on_error  (default: critical)
contains            | no             | ok
not_contains        | yes            | status_on_error
not_contains        | no             | ok
regex_match         | yes            | status_on_error
regex_match         | no             | ok
regex_no_match      | yes            | status_on_error
regex_no_match      | no             | ok
"""

import re
from collections import deque
from datetime import datetime

from app.checks import BaseCheck, register_check


@register_check('log_pattern', 'Log Pattern Check')
class LogPatternCheck(BaseCheck):

    @classmethod
    def get_config_fields(cls):
        return [
            {
                'name': 'target_type',
                'label': 'Target Type',
                'type': 'select',
                'required': True,
                'options': [
                    ('local', 'Local Host'),
                    ('remote', 'Remote Host (SSH)'),
                ],
                'help_text': 'Where the log file resides.',
            },
            {
                'name': 'ssh_host_id',
                'label': 'SSH Host',
                'type': 'ssh_host_select',
                'required': False,
                'help_text': 'SSH host to connect to (required for remote checks).',
                'depends_on': {'target_type': 'remote'},
            },
            {
                'name': 'log_file',
                'label': 'Log File Path',
                'type': 'text',
                'required': True,
                'help_text': 'Absolute path to the log file, e.g. /var/log/myapp/app.log',
            },
            {
                'name': 'pattern',
                'label': 'Search Pattern',
                'type': 'text',
                'required': True,
                'help_text': 'Plain text string or regex pattern to search for.',
            },
            {
                'name': 'pattern_type',
                'label': 'Pattern Evaluation',
                'type': 'select',
                'required': True,
                'options': [
                    ('contains',      'Contains – pattern found means unhealthy'),
                    ('not_contains',  'Not Contains – pattern absent means unhealthy'),
                    ('regex_match',   'Regex Match – match found means unhealthy'),
                    ('regex_no_match', 'Regex No-Match – no match means unhealthy'),
                ],
                'help_text': (
                    'Use "Contains" to flag errors (e.g. pattern="ERROR"). '
                    'Use "Not Contains" to ensure a heartbeat string is present.'
                ),
            },
            {
                'name': 'lines_to_check',
                'label': 'Last N Lines to Check',
                'type': 'number',
                'required': False,
                'default': '100',
                'help_text': 'Number of tail lines to scan. Set to 0 to scan the entire file.',
            },
            {
                'name': 'status_on_error',
                'label': 'Status When Condition Triggered',
                'type': 'select',
                'required': False,
                'options': [
                    ('critical', 'Critical'),
                    ('warning',  'Warning'),
                ],
                'default': 'critical',
                'help_text': 'Severity level reported when the pattern condition is met.',
            },
        ]

    # ------------------------------------------------------------------
    # Execute
    # ------------------------------------------------------------------

    def execute(self, check_definition):
        from app.models import CheckResult, SSHHost

        cfg = check_definition.config
        result = CheckResult(
            check_id=check_definition.id,
            executed_at=datetime.utcnow()
        )

        try:
            target_type = cfg.get('target_type', 'local')
            log_file = (cfg.get('log_file') or '').strip()
            pattern = (cfg.get('pattern') or '').strip()
            pattern_type = cfg.get('pattern_type', 'contains')
            lines_to_check = int(cfg.get('lines_to_check') or 100)
            status_on_error = cfg.get('status_on_error', 'critical')

            if not log_file:
                result.status = 'unknown'
                result.message = 'log_file is not configured'
                return result
            if not pattern:
                result.status = 'unknown'
                result.message = 'pattern is not configured'
                return result

            # ---- read content ----
            if target_type == 'local':
                content = self._read_local(log_file, lines_to_check)
                source_label = 'local:{}'.format(log_file)
            else:
                ssh_host_id = cfg.get('ssh_host_id')
                if not ssh_host_id:
                    result.status = 'unknown'
                    result.message = 'No SSH host selected for remote check'
                    return result
                ssh_host = SSHHost.query.get(int(ssh_host_id))
                if not ssh_host:
                    result.status = 'unknown'
                    result.message = 'SSH host ID {} not found'.format(ssh_host_id)
                    return result
                content = self._read_remote(ssh_host, log_file, lines_to_check)
                source_label = '{}:{}'.format(ssh_host.hostname, log_file)

            # ---- evaluate pattern ----
            found = self._match(content, pattern, pattern_type)

            result.details = {
                'source': source_label,
                'pattern': pattern,
                'pattern_type': pattern_type,
                'lines_to_check': lines_to_check,
                'match_found': found,
            }

            # ---- derive status ----
            condition_triggered = (
                (pattern_type in ('contains', 'regex_match') and found) or
                (pattern_type in ('not_contains', 'regex_no_match') and not found)
            )

            if condition_triggered:
                result.status = status_on_error
                if pattern_type in ('contains', 'regex_match'):
                    result.message = 'Pattern "{}" found in {}'.format(pattern, source_label)
                else:
                    result.message = 'Expected pattern "{}" NOT found in {}'.format(
                        pattern, source_label)
            else:
                result.status = 'ok'
                if pattern_type in ('contains', 'regex_match'):
                    result.message = 'Pattern absent – {} is healthy'.format(source_label)
                else:
                    result.message = 'Expected pattern present – {} is healthy'.format(source_label)

        except FileNotFoundError:
            result.status = 'critical'
            result.message = 'Log file not found: {}'.format(cfg.get('log_file', ''))
        except PermissionError:
            result.status = 'critical'
            result.message = 'Permission denied reading: {}'.format(cfg.get('log_file', ''))
        except re.error as exc:
            result.status = 'unknown'
            result.message = 'Invalid regex pattern: {}'.format(exc)
        except Exception as exc:
            result.status = 'critical'
            result.message = 'Check error: {}'.format(exc)

        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _read_local(self, path, last_n):
        """Read a local log file, returning the last N lines as a string."""
        with open(path, 'r', errors='replace') as fh:
            if last_n > 0:
                lines = deque(fh, maxlen=last_n)
                return ''.join(lines)
            return fh.read()

    def _read_remote(self, ssh_host, path, last_n):
        """Fetch remote log content via SSH using paramiko."""
        import paramiko

        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        kwargs = {
            'hostname': ssh_host.hostname,
            'port': ssh_host.port or 22,
            'username': ssh_host.username,
            'timeout': 30,
        }
        if ssh_host.auth_type == 'key' and ssh_host.key_path:
            kwargs['key_filename'] = ssh_host.key_path
        elif ssh_host.auth_type == 'password' and ssh_host.password:
            kwargs['password'] = ssh_host.password

        try:
            client.connect(**kwargs)
            cmd = ('tail -n {} "{}"'.format(last_n, path)
                   if last_n > 0 else 'cat "{}"'.format(path))
            _, stdout, stderr = client.exec_command(cmd, timeout=30)
            content = stdout.read().decode('utf-8', errors='replace')
            err = stderr.read().decode('utf-8', errors='replace').strip()
            if err and not content:
                raise Exception('Remote error: {}'.format(err))
            return content
        finally:
            client.close()

    def _match(self, content, pattern, pattern_type):
        """Return True if the pattern is found in content."""
        if pattern_type == 'contains':
            return pattern in content
        if pattern_type == 'not_contains':
            return pattern in content
        if pattern_type in ('regex_match', 'regex_no_match'):
            return bool(re.search(pattern, content, re.MULTILINE))
        return False
