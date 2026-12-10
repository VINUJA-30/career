"""Test fixtures for the Career Connect backend.

The app module builds the Flask app and its tables at import time, so the test
database URL and a test-only JWT secret are set *before* importing ``app``.
Every test gets a fresh schema, which keeps the adaptive-logic assertions
independent from the developer database.
"""

import os
import sys
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEST_DIR = Path(tempfile.mkdtemp(prefix='career-tests-'))
os.environ['DATABASE_URL'] = f"sqlite:///{_TEST_DIR / 'career_test.db'}"
os.environ['JWT_SECRET_KEY'] = 'pytest-only-jwt-secret-key-0123456789abcdef'
os.environ['SECRET_KEY'] = 'pytest-only-flask-secret'
# Keep the suite deterministic and offline: no provider key means the local
# understanding engine answers, which is what the assertions describe.
for _provider_key in ('OPENAI_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY',
                      'ANTHROPIC_API_KEY', 'HF_TOKEN'):
    os.environ.pop(_provider_key, None)

# The in-process limiter is per user+route and would trip across tests in one
# process; 0 disables a bucket (production keeps the defaults from the API).
os.environ['SIDEKICK_RATE_LIMIT_CHAT'] = '0'
os.environ['SIDEKICK_RATE_LIMIT_QUIZ'] = '0'
os.environ['SIDEKICK_RATE_LIMIT_DEFAULT'] = '0'

import pytest  # noqa: E402  (import after environment setup)

from app import app as flask_app  # noqa: E402
from models import db  # noqa: E402


@pytest.fixture()
def client():
    with flask_app.app_context():
        db.drop_all()
        db.create_all()
    yield flask_app.test_client()
    with flask_app.app_context():
        db.session.remove()


@pytest.fixture()
def app_ctx():
    with flask_app.app_context():
        yield flask_app
