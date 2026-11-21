"""Production settings fail closed for unsafe boots (NF-SEC-005)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[3]


def _base_env() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "DEBUG": "0",
            "SECRET_KEY": "x" * 50,
            "ALLOWED_HOSTS": "staging.nestfind.example.ke",
            "DATABASE_URL": "postgres://nestfind:nestfind@db:5432/nestfind",
            "FRONTEND_URL": "https://staging.nestfind.example.ke",
            "CORS_ORIGINS": "https://staging.nestfind.example.ke",
            "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "DEFAULT_FROM_EMAIL": "noreply@staging.nestfind.example.ke",
            "PRIVACY_SUPPORT_EMAIL": "privacy@staging.nestfind.example.ke",
            "SECURITY_CACHE_URL": "redis://redis:6379/0",
            "TRUSTED_BFF_IPS": "127.0.0.1",
            "STATIC_ROOT": "/var/nestfind/static",
            "MEDIA_ROOT": "/var/nestfind/media/public",
            "PRIVATE_MEDIA_ROOT": "/var/nestfind/media/private",
            "PYTHONPATH": str(BACKEND_ROOT),
            "NESTFIND_LOAD_DOTENV": "0",
        }
    )
    return env


def _import_production(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", "import config.production_settings"],
        cwd=str(BACKEND_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_production_rejects_debug_true():
    env = _base_env()
    env["DEBUG"] = "true"
    result = _import_production(env)
    assert result.returncode != 0
    assert "DEBUG" in (result.stderr + result.stdout)


def test_production_rejects_weak_secret_key():
    env = _base_env()
    env["SECRET_KEY"] = "dev-only-insecure-secret-key-change-me-32b+"
    result = _import_production(env)
    assert result.returncode != 0
    assert "SECRET_KEY" in (result.stderr + result.stdout)
