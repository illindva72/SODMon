"""
Process / PID Check
-------------------
Verifies that one or more processes are running on a local or remote host,
reports how long each has been running, and flags memory usage if a threshold
is configured.

Remote checks use ``ps`` via SSH; local checks use ``psutil``.
"""

from datetime import datetime

from app.checks import BaseCheck, register_check


@register_check('process', 'Process / PID Check')
class ProcessCheck(BaseCheck):

    @classmethod
    def get_config_fields(cls):
        return [
            {
                'name': 'target_type',
                'label': 'Target Type',
                'type': 'select',
                'required': True,
                'options': [
                    ('local',  'Local Host'),
                    ('remote', 'Remote Host (SSH)'),
                ],
                'help_text': 'Where to look for the process.',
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
                'name': 'process_name',
                'label': 'Process Name (substring match)',
                'type': 'text',
                'required': False,
                'help_text': (
                    'Name or partial name of the process to find, e.g. "java", "python3", '
                    '"myapp". Matched against process name AND command line.'
                ),
            },
            {
                'name': 'pid',
                'label': 'Specific PID',
                'type': 'number',
                'required': False,
                'help_text': 'Check a specific PID. If set, overrides process name search.',
            },
            {
                'name': 'expected_count',
                'label': 'Expected Running Instances',
                'type': 'select',
                'required': True,
                'options': [
                    ('at_least_one', 'At least one'),
                    ('exactly_one',  'Exactly one'),
                    ('none',         'None (process must be stopped)'),
                ],
                'default': 'at_least_one',
                'help_text': 'What constitutes a healthy state.',
            },
            {
                'name': 'max_memory_mb',
                'label': 'Memory Threshold (MB, RSS)',
                'type': 'number',
                'required': False,
                'default': '0',
                'help_text': (
                    'Warn when any matched process exceeds this RSS memory usage in MB. '
                    'Set to 0 to disable the memory check.'
                ),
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

            if target_type == 'local':
                processes = self._get_local_processes(cfg)
                host_label = 'localhost'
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
                processes = self._get_remote_processes(ssh_host, cfg)
                host_label = ssh_host.hostname

            self._evaluate(result, processes, cfg, host_label)

        except Exception as exc:
            result.status = 'critical'
            result.message = 'Process check error: {}'.format(exc)

        return result

    # ------------------------------------------------------------------
    # Local process collection (psutil)
    # ------------------------------------------------------------------

    def _get_local_processes(self, cfg):
        import psutil

        pid_str = (cfg.get('pid') or '').strip()
        proc_name = (cfg.get('process_name') or '').strip().lower()
        processes = []

        if pid_str:
            try:
                p = psutil.Process(int(pid_str))
                processes.append(self._psutil_to_dict(p))
            except psutil.NoSuchProcess:
                pass  # process list stays empty → will be flagged in _evaluate
        elif proc_name:
            for p in psutil.process_iter(['pid', 'name', 'cmdline', 'create_time',
                                          'memory_info', 'status']):
                try:
                    pname = (p.info.get('name') or '').lower()
                    cmdline = ' '.join(p.info.get('cmdline') or []).lower()
                    if proc_name in pname or proc_name in cmdline:
                        processes.append(self._psutil_to_dict(p))
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass

        return processes

    def _psutil_to_dict(self, p):
        import psutil
        try:
            with p.oneshot():
                create_time = datetime.fromtimestamp(p.create_time())
                uptime_secs = int((datetime.now() - create_time).total_seconds())
                mem = p.memory_info()
                return {
                    'pid': p.pid,
                    'name': p.name(),
                    'status': p.status(),
                    'started_at': create_time.strftime('%Y-%m-%d %H:%M:%S'),
                    'uptime_seconds': uptime_secs,
                    'uptime_human': _fmt_uptime(uptime_secs),
                    'memory_rss_mb': round(mem.rss / 1048576, 2),
                    'memory_vms_mb': round(mem.vms / 1048576, 2),
                }
        except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
            return {'pid': p.pid, 'name': '?', 'error': str(exc),
                    'memory_rss_mb': 0, 'uptime_human': '?'}

    # ------------------------------------------------------------------
    # Remote process collection (SSH + ps)
    # ------------------------------------------------------------------

    def _get_remote_processes(self, ssh_host, cfg):
        import paramiko

        pid_str = (cfg.get('pid') or '').strip()
        proc_name = (cfg.get('process_name') or '').strip()

        if not pid_str and not proc_name:
            return []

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

            if pid_str:
                # Fetch start time and memory for a specific PID
                cmd = (
                    'ps -p {pid} -o pid=,comm=,stat=,rss=,vsz=,etime= 2>/dev/null; '
                    'stat -c %Y /proc/{pid} 2>/dev/null || echo ""'
                ).format(pid=pid_str)
            else:
                # Search by name in full ps aux
                cmd = "ps aux | awk 'NR==1 || tolower($11) ~ /{name}/' | grep -v grep".format(
                    name=proc_name.lower()
                )

            _, stdout, _ = client.exec_command(cmd, timeout=30)
            output = stdout.read().decode('utf-8', errors='replace').strip()
            return self._parse_ps(output, bool(pid_str))
        finally:
            client.close()

    def _parse_ps(self, output, is_pid_search):
        """Parse ``ps`` output into list of process dicts."""
        processes = []
        for line in output.splitlines():
            line = line.strip()
            if not line or line.startswith('USER') or line.startswith('PID'):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            try:
                if is_pid_search:
                    # ps -p output: pid comm stat rss vsz etime
                    proc = {
                        'pid': int(parts[0]),
                        'name': parts[1] if len(parts) > 1 else '?',
                        'status': parts[2] if len(parts) > 2 else '?',
                        'memory_rss_mb': round(int(parts[3]) / 1024, 2) if len(parts) > 3 else 0,
                        'memory_vms_mb': round(int(parts[4]) / 1024, 2) if len(parts) > 4 else 0,
                        'uptime_human': parts[5] if len(parts) > 5 else '?',
                    }
                else:
                    # ps aux output: USER PID %CPU %MEM VSZ RSS TTY STAT START TIME COMMAND
                    proc = {
                        'pid': int(parts[1]),
                        'name': parts[10] if len(parts) > 10 else '?',
                        'status': parts[7] if len(parts) > 7 else '?',
                        'memory_rss_mb': round(int(parts[5]) / 1024, 2) if len(parts) > 5 else 0,
                        'memory_vms_mb': round(int(parts[4]) / 1024, 2) if len(parts) > 4 else 0,
                        'uptime_human': parts[9] if len(parts) > 9 else '?',
                        'started_at': parts[8] if len(parts) > 8 else '?',
                    }
                processes.append(proc)
            except (ValueError, IndexError):
                continue
        return processes

    # ------------------------------------------------------------------
    # Evaluation
    # ------------------------------------------------------------------

    def _evaluate(self, result, processes, cfg, host_label):
        expected = cfg.get('expected_count', 'at_least_one')
        max_mem = float(cfg.get('max_memory_mb') or 0)
        count = len(processes)

        result.details = {
            'host': host_label,
            'process_count': count,
            'processes': processes,
        }

        # --- count check ---
        if expected == 'none':
            if count > 0:
                result.status = 'critical'
                result.message = (
                    '{} process instance(s) found on {} – expected none'.format(count, host_label)
                )
                return
            result.status = 'ok'
            result.message = 'Process is stopped as expected on {}'.format(host_label)
            return

        if count == 0:
            result.status = 'critical'
            result.message = 'No matching process found on {}'.format(host_label)
            return

        if expected == 'exactly_one' and count > 1:
            result.status = 'warning'
            result.message = '{} duplicate instances found on {} (expected 1)'.format(
                count, host_label)
            return

        # --- memory check ---
        if max_mem > 0:
            for proc in processes:
                mem = proc.get('memory_rss_mb', 0) or 0
                if mem > max_mem:
                    result.status = 'warning'
                    result.message = (
                        'PID {} ({}) on {} uses {:.1f} MB RSS – limit is {:.0f} MB'.format(
                            proc.get('pid', '?'),
                            proc.get('name', '?'),
                            host_label, mem, max_mem)
                    )
                    return

        # --- all good ---
        summaries = []
        for proc in processes:
            parts = ['PID {}'.format(proc.get('pid', '?'))]
            if proc.get('uptime_human') and proc.get('uptime_human') != '?':
                parts.append('up {}'.format(proc['uptime_human']))
            if proc.get('memory_rss_mb') is not None:
                parts.append('{} MB RSS'.format(proc['memory_rss_mb']))
            summaries.append(', '.join(parts))

        result.status = 'ok'
        result.message = '{} process(es) on {}: {}'.format(
            count, host_label, ' | '.join(summaries))


# ------------------------------------------------------------------
# Utilities
# ------------------------------------------------------------------

def _fmt_uptime(seconds):
    """Convert seconds into 'Xd Xh Xm Xs' string."""
    days, rem = divmod(int(seconds), 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append('{}d'.format(days))
    if hours:
        parts.append('{}h'.format(hours))
    if minutes:
        parts.append('{}m'.format(minutes))
    if not parts:
        parts.append('{}s'.format(secs))
    return ' '.join(parts)
