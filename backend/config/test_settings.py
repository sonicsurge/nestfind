"""Fail-closed settings used by pytest and CI only."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse


def _test_database_url() -> str:
    value = os.environ.get("NESTFIND_TEST_DATABASE_URL", "").strip()
    if not value:
        raise RuntimeError(
            "NESTFIND_TEST_DATABASE_URL is required for tests; refusing to use DATABASE_URL."
        )
    parsed = urlparse(value)
    database_name = parsed.path.lstrip("/")
    safe_hosts = {"127.0.0.1", "::1", "localhost", "postgres"}
    if (
        parsed.scheme not in {"postgres", "postgresql"}
        or parsed.hostname not in safe_hosts
        or not database_name.startswith("nestfind_test_")
    ):
        raise RuntimeError(
            "Refusing unsafe test database: use PostgreSQL on a disposable "
            "loopback/CI host with a nestfind_test_ database name."
        )
    return value


TEST_ARTIFACT_ROOT = Path(tempfile.mkdtemp(prefix="nestfind-test-"))
TEST_MEDIA_ROOT = TEST_ARTIFACT_ROOT / "media"
TEST_PRIVATE_MEDIA_ROOT = TEST_ARTIFACT_ROOT / "private-media"
TEST_MEDIA_ROOT.mkdir()
TEST_PRIVATE_MEDIA_ROOT.mkdir()

# These are set before importing base settings so neither dotenv nor an ambient
# deployment setting can affect database, storage, mail, cache, or origins.
os.environ["NESTFIND_LOAD_DOTENV"] = "0"
os.environ["NESTFIND_TESTING"] = "1"
os.environ["DATABASE_URL"] = _test_database_url()
os.environ["MEDIA_ROOT"] = str(TEST_MEDIA_ROOT)
os.environ["PRIVATE_MEDIA_ROOT"] = str(TEST_PRIVATE_MEDIA_ROOT)
os.environ["EMAIL_BACKEND"] = "django.core.mail.backends.locmem.EmailBackend"
os.environ["SECURITY_CACHE_URL"] = ""
os.environ["CORS_ORIGINS"] = "http://testserver"
os.environ["FRONTEND_URL"] = "http://testserver"
os.environ["PRIVACY_SUPPORT_EMAIL"] = "privacy-test@invalid.nestfind"
os.environ["ALLOWED_HOSTS"] = "testserver,localhost,127.0.0.1"
os.environ["DEBUG"] = "false"

from .settings import *  # noqa: F403,E402

SECRET_KEY = "test-only-secret-key-not-for-deployment"
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "nestfind-test-default",
    },
    "security": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "nestfind-test-security",
    },
}
SECURITY_CACHE_ALIAS = "security"

# Production hashing is slow on purpose, and tests create hundreds of accounts.
# A fast hasher keeps the suite quick; what the tests check stays the same.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
