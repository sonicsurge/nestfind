"""PR-9.39 (FE-03): refresh under production settings needs the forwarded proto.

Ported from the 2026-11-26 fresh-review prod_overlay_probe. The BFF must send
``X-Forwarded-Proto: https`` on its refresh call, otherwise SECURE_SSL_REDIRECT
answers 301 before the view runs. The probe runs in a subprocess because the
suite itself uses test settings. No database query is made (a garbage token is
rejected while parsing).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[3]

PROBE = r"""
import json, os, sys
import django
django.setup()
from django.test import Client

c = Client(raise_request_exception=False)
host = "staging.invalid.test"
body = '{"refresh":"x.y.z"}'
no_proto = c.post("/api/v1/auth/refresh/", data=body, content_type="application/json",
                  HTTP_HOST=host)
with_proto = c.post("/api/v1/auth/refresh/", data=body, content_type="application/json",
                    HTTP_HOST=host, HTTP_X_FORWARDED_PROTO="https")
print(json.dumps({"no_proto": no_proto.status_code, "with_proto": with_proto.status_code}))
"""


def _production_env(root: str) -> dict[str, str]:
    env = os.environ.copy()
    for name in ("static", "media", "private"):
        os.makedirs(os.path.join(root, name), exist_ok=True)
    env.update(
        {
            "NESTFIND_LOAD_DOTENV": "0",
            "DJANGO_SETTINGS_MODULE": "config.production_settings",
            "DEBUG": "false",
            "SECRET_KEY": "synthetic-refresh-test-" + "x" * 60,
            "ALLOWED_HOSTS": "staging.invalid.test",
            "DATABASE_URL": "postgres://u:p@db.invalid.test:5432/none",
            "FRONTEND_URL": "https://staging.invalid.test",
            "CORS_ORIGINS": "https://staging.invalid.test",
            "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
            "DEFAULT_FROM_EMAIL": "noreply@staging.invalid.test",
            "PRIVACY_SUPPORT_EMAIL": "privacy@staging.invalid.test",
            "SECURITY_CACHE_URL": "redis://127.0.0.1:1/0",
            "TRUSTED_BFF_IPS": "127.0.0.1",
            "STATIC_ROOT": os.path.join(root, "static"),
            "MEDIA_ROOT": os.path.join(root, "media"),
            "PRIVATE_MEDIA_ROOT": os.path.join(root, "private"),
            "PYTHONPATH": str(BACKEND_ROOT),
        }
    )
    return env


def test_refresh_redirects_without_forwarded_proto_and_reaches_view_with_it():
    with tempfile.TemporaryDirectory(prefix="nf-refresh-prod-") as root:
        result = subprocess.run(
            [sys.executable, "-c", PROBE],
            cwd=str(BACKEND_ROOT),
            env=_production_env(root),
            capture_output=True,
            text=True,
            check=False,
        )
    assert result.returncode == 0, result.stderr
    codes = json.loads(result.stdout.strip().splitlines()[-1])
    # Without the header Django answers the SSL redirect: exactly what the old
    # BFF refreshSession() hit. The BFF unit test proves it now sends the header.
    assert codes["no_proto"] == 301
    # With the header the request reaches the view (invalid token -> 401).
    assert codes["with_proto"] == 401
