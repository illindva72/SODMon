# SODMon – Service Operations Dashboard Monitor

A Flask-based health-check dashboard for monitoring business applications.  
Checks run locally or over SSH, results are stored in SQLite, and monthly statistics are available from the UI.

---

## Prerequisites

| Requirement | Notes |
|---|---|
| RHEL 8 | Tested on RHEL 8.x |
| Python 3.6 | Ships with RHEL 8 (`python3` → 3.6) |
| `pip` for Python 3.6 | See step 2 if missing |
| SSH key access (optional) | Required only for remote checks |
| Internet access or local PyPI mirror | For installing packages |

---

## Step-by-Step Setup

### 1. Install system dependencies

```bash
sudo dnf install -y python3 python3-pip python3-devel gcc
```

> If `python3 --version` shows anything older than 3.6, install the SCL package:
> ```bash
> sudo dnf install -y python36
> ```

Verify the version:

```bash
python3 --version
# Python 3.6.x
```

---

### 2. Ensure `pip` and `venv` are available

```bash
python3 -m pip --version          # should print pip version
python3 -m venv --help            # should print venv help
```

If `pip` is missing:

```bash
sudo dnf install -y python3-pip
# or use the get-pip bootstrap:
curl https://bootstrap.pypa.io/pip/3.6/get-pip.py -o get-pip.py
python3 get-pip.py --user
```

---

### 3. Clone / copy the application

```bash
# Using git
git clone <your-repo-url> /opt/sodmon
cd /opt/sodmon

# Or copy the files manually and navigate to the folder
cd /opt/sodmon
```

---

### 4. Create a Python 3.6 virtual environment

```bash
python3 -m venv venv
```

This creates a `venv/` folder inside the project directory.

Activate the virtual environment:

```bash
source venv/bin/activate
```

Your prompt will change to `(venv) ...` to confirm activation.

Upgrade `pip` inside the venv to its latest version compatible with Python 3.6:

```bash
pip install --upgrade "pip<21.4"
```

> `pip` versions ≥ 21.4 dropped Python 3.6 support. The constraint above ensures you get the latest pip that still works.

---

### 5. Install application dependencies

```bash
pip install -r requirements.txt
```

All packages in `requirements.txt` are pinned to versions compatible with Python 3.6.

Verify Flask installed correctly:

```bash
flask --version
# Flask 1.1.4
# Python 3.6.x
```

---

### 6. Set environment variables (optional but recommended)

```bash
export FLASK_APP=run.py
export FLASK_ENV=production
export SODMON_SECRET_KEY="replace-with-a-long-random-string"

# Optional: custom database location
# export DATABASE_URL="sqlite:////opt/sodmon/sodmon.db"

# Optional: per-check SSH timeout in seconds (default: 30)
# export CHECK_TIMEOUT=30
```

To make these permanent, add them to `/etc/profile.d/sodmon.sh` or the service unit file (see step 9).

---

### 7. Initialise the database

The database is created automatically on first startup. To create it manually before the first run:

```bash
flask shell
```

Inside the shell:

```python
from app import db
db.create_all()
exit()
```

Or simply proceed to the next step — the tables are created when the app starts.

---

### 8. Start the application (development / quick test)

```bash
python run.py
```

The server starts on `http://0.0.0.0:5000`.  
Open a browser and navigate to `http://<server-ip>:5000`.

To bind to a specific interface:

```bash
# Edit run.py last line if needed, or use gunicorn (step 9)
```

---

### 9. Run as a production service with Gunicorn

Install Gunicorn (already included via pip, but verify):

```bash
pip show gunicorn 2>/dev/null || pip install "gunicorn==20.1.0"
```

Test Gunicorn manually:

```bash
gunicorn -w 4 -b 0.0.0.0:5000 run:app
```

#### Create a systemd service unit

```bash
sudo tee /etc/systemd/system/sodmon.service > /dev/null <<EOF
[Unit]
Description=SODMon - Service Operations Dashboard Monitor
After=network.target

[Service]
Type=simple
User=sodmon
Group=sodmon
WorkingDirectory=/opt/sodmon
Environment="PATH=/opt/sodmon/venv/bin"
Environment="FLASK_APP=run.py"
Environment="FLASK_ENV=production"
Environment="SODMON_SECRET_KEY=replace-with-a-long-random-string"
ExecStart=/opt/sodmon/venv/bin/gunicorn -w 4 -b 0.0.0.0:5000 run:app
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
```

Create a dedicated service user (optional but recommended):

```bash
sudo useradd -r -s /sbin/nologin sodmon
sudo chown -R sodmon:sodmon /opt/sodmon
```

Enable and start the service:

```bash
sudo systemctl daemon-reload
sudo systemctl enable sodmon
sudo systemctl start sodmon
sudo systemctl status sodmon
```

---

### 10. Open the firewall port (if needed)

```bash
sudo firewall-cmd --permanent --add-port=5000/tcp
sudo firewall-cmd --reload
```

---

### 11. Configure checks via the UI

1. Navigate to `http://<server-ip>:5000`
2. Go to **SSH Hosts** → add any remote hosts needed for remote checks
3. Go to **Applications** → create a logical group (e.g. `Payroll`, `ERP`)
4. Go to **Checks** → create checks under each application:
   - **Log Pattern Check** – scans a log file for a text/regex pattern
   - **Process / PID Check** – verifies a process is running and checks memory
5. Return to the **Dashboard** to see live status and use **Run All Checks**

---

### 12. Schedule automated check runs (cron)

Run all enabled checks every 5 minutes:

```bash
crontab -e
```

Add:

```
*/5 * * * * cd /opt/sodmon && /opt/sodmon/venv/bin/flask run-checks >> /var/log/sodmon-checks.log 2>&1
```

Run checks for a single application (replace `1` with the actual application ID):

```
*/5 * * * * cd /opt/sodmon && /opt/sodmon/venv/bin/flask run-checks --app-id 1 >> /var/log/sodmon-checks.log 2>&1
```

> Make sure `FLASK_APP` and `SODMON_SECRET_KEY` are set for the cron user, or inline them:
> ```
> */5 * * * * cd /opt/sodmon && FLASK_APP=run.py /opt/sodmon/venv/bin/flask run-checks >> /var/log/sodmon-checks.log 2>&1
> ```

---

## Directory Structure

```
/opt/sodmon/
├── run.py                  # Entry point
├── config.py               # Configuration (reads from environment)
├── requirements.txt        # Pinned dependencies
├── sodmon.db               # SQLite database (auto-created)
├── venv/                   # Python virtual environment
└── app/
    ├── __init__.py         # App factory
    ├── models.py           # Database models
    ├── checks/             # Check plugins
    │   ├── __init__.py     # Plugin registry & BaseCheck
    │   ├── log_pattern.py  # Log pattern check
    │   └── process_check.py# Process/PID check
    ├── routes/             # Flask blueprints
    ├── templates/          # Jinja2 HTML templates
    └── static/             # CSS / JS assets
```

---

## Adding a New Check Type

1. Create `app/checks/my_check.py`:

```python
from app.checks import BaseCheck, register_check

@register_check('my_type', 'My Check Display Name')
class MyCheck(BaseCheck):

    @classmethod
    def get_config_fields(cls):
        return [
            {'name': 'my_param', 'label': 'My Parameter',
             'type': 'text', 'required': True, 'help_text': 'Describe this field.'},
        ]

    def execute(self, check_definition):
        from app.models import CheckResult
        from datetime import datetime
        cfg = check_definition.config
        result = CheckResult(check_id=check_definition.id, executed_at=datetime.utcnow())
        # ... your logic here ...
        result.status = 'ok'
        result.message = 'All good'
        return result
```

2. Register it in `app/__init__.py`:

```python
import app.checks.my_check   # noqa: F401
```

The new check type appears automatically in the **New Check** form, dashboard, and history pages.

---

## Updating the Application

```bash
cd /opt/sodmon
source venv/bin/activate
git pull                      # or copy new files
pip install -r requirements.txt
sudo systemctl restart sodmon
```

---

## Troubleshooting

| Problem | Resolution |
|---|---|
| `ModuleNotFoundError: No module named 'flask'` | Virtual environment not activated – run `source venv/bin/activate` |
| `pip install` fails with SSL errors | Use `pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt` |
| SSH check returns `Authentication failed` | Verify `key_path` is readable by the `sodmon` user; check permissions with `chmod 600 ~/.ssh/id_rsa` |
| `Address already in use` on port 5000 | Change port: `gunicorn -w 4 -b 0.0.0.0:8080 run:app` and update firewall rule |
| Database locked errors under load | Reduce `-w` worker count to `1` (SQLite does not support concurrent writes well at scale) |
| Check always shows `unknown` | Check type may not be imported in `app/__init__.py` |
