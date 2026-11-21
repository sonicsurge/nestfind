"""PR-9.25 containment: Nginx share-path log maps + production privacy mailbox."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[4]
BACKEND_ROOT = REPO_ROOT / "backend"


@pytest.mark.parametrize(
    "relative",
    [
        "deploy/nginx/nestfind.conf.template",
        "deploy/qemu/nginx/nestfind-quick-tunnel.conf.template",
    ],
)
def test_nginx_suppresses_both_brief_share_path_shapes(relative):
    text = (REPO_ROOT / relative).read_text(encoding="utf-8")
    assert "~^/brief-share/" in text
    assert "~^/api/v1/public/brief-share/" in text


def test_production_privacy_mailbox_rejects_placeholders():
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
            "PRIVACY_SUPPORT_EMAIL": "privacy@example.com",
            "SECURITY_CACHE_URL": "redis://redis:6379/0",
            "TRUSTED_BFF_IPS": "127.0.0.1",
            "STATIC_ROOT": "/var/nestfind/static",
            "MEDIA_ROOT": "/var/nestfind/media/public",
            "PRIVATE_MEDIA_ROOT": "/var/nestfind/media/private",
            "PYTHONPATH": str(BACKEND_ROOT),
        }
    )
    result = subprocess.run(
        [sys.executable, "-c", "import config.production_settings"],
        cwd=str(BACKEND_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "non-placeholder" in (result.stderr + result.stdout)
