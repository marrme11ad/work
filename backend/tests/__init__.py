"""Security and behaviour tests. Run them from the project folder, on any system:

    npm test

(which runs "python -m unittest" in the backend folder with the backend's own Python, backend/.venv).

They use a throw-away data folder and secrets file created here, never the real ones, and they never
contact another service: outbound requests are replaced with stand-ins inside each test.
"""

import atexit
import logging
import os
import shutil
import tempfile

_workspace = tempfile.mkdtemp(prefix="supply-chain-ai-tests-")
atexit.register(shutil.rmtree, _workspace, ignore_errors=True)

os.environ["SCM_DATA_DIR"] = os.path.join(_workspace, "data")
os.environ["SCM_SECRETS_FILE"] = os.path.join(_workspace, "secrets.env")
os.environ["SCM_UI_NOTES_FILE"] = os.path.join(_workspace, "ui-notes.json")
os.environ["SCM_DISABLE_SCHEDULER"] = "1"
os.environ["SCM_DISABLE_SIGNALS"] = "1"
logging.getLogger("mailer").setLevel(logging.ERROR)  # "saved to the outbox" notices would drown the results
for _name in (
    "STRIPE_SECRET_KEY",
    "STRIPE_WEBHOOK_SECRET",
    "ANTHROPIC_API_KEY",
    "OPEN_METEO_API_KEY",
    "SMTP_PASSWORD",
    "SMTP_HOST",
    "PUBLIC_URL",
):
    os.environ.pop(_name, None)
    os.environ.pop(f"{_name}_FILE", None)
