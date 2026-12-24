"""Django settings for Nestfind."""

import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent

# Test settings set this before importing the base module. Do not let a
# repository dotenv file redirect test imports to a developer database.
if os.getenv("NESTFIND_LOAD_DOTENV", "1") == "1":
    load_dotenv(REPO_ROOT / ".env")

SECRET_KEY = os.getenv(
    "SECRET_KEY",
    "dev-only-insecure-secret-key-change-me-32b+",
)
DEBUG = os.getenv("DEBUG", "true").lower() in ("1", "true", "yes")
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "apps.core",
    "apps.accounts",
    "apps.verification",
    "apps.universities",
    "apps.listings",
    "apps.content",
    "apps.scouts",
    "apps.lifecycle.apps.LifecycleConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.TrustedBFFClientIPMiddleware",
    "apps.core.middleware.SensitiveResponseHeadersMiddleware",
    "apps.core.middleware.RefuseNullCharacterMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgres://nestfind:nestfind@localhost:5432/nestfind",
)
DATABASES = {
    "default": dj_database_url.parse(
        DATABASE_URL,
        conn_max_age=600,
        # A database restart ends kept connections. Test one before using it again.
        conn_health_checks=True,
        engine="django.db.backends.postgresql",
    )
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Nairobi"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Public listing photos (separate from private ID vault)
_media_root_env = os.getenv("MEDIA_ROOT", "").strip()
MEDIA_ROOT = Path(_media_root_env) if _media_root_env else BASE_DIR / "media"
MEDIA_URL = os.getenv("MEDIA_URL", "/media/")

# Private ID vault — never served via MEDIA_URL / public static (ADR-005)
_private_media_env = os.getenv("PRIVATE_MEDIA_ROOT", "").strip()
PRIVATE_MEDIA_ROOT = (
    Path(_private_media_env) if _private_media_env else BASE_DIR / "private_media"
)
# Cap request body; per-file limits enforced in verification serializers
DATA_UPLOAD_MAX_MEMORY_SIZE = int(
    os.getenv("DATA_UPLOAD_MAX_MEMORY_SIZE", str(6 * 1024 * 1024))
)
FILE_UPLOAD_MAX_MEMORY_SIZE = int(
    os.getenv("FILE_UPLOAD_MAX_MEMORY_SIZE", str(5 * 1024 * 1024))
)
NESTFIND_RESTORE_MODE = os.getenv("NESTFIND_RESTORE_MODE", "0") == "1"
NESTFIND_RESTORE_RUN_ID = os.getenv("NESTFIND_RESTORE_RUN_ID", "").strip()
VERIFICATION_MAX_UPLOAD_BYTES = int(
    os.getenv("VERIFICATION_MAX_UPLOAD_BYTES", str(5 * 1024 * 1024))
)
LISTING_MAX_UPLOAD_BYTES = int(
    os.getenv("LISTING_MAX_UPLOAD_BYTES", str(5 * 1024 * 1024))
)
MEDIA_MAX_UPLOAD_BYTES = int(
    os.getenv("MEDIA_MAX_UPLOAD_BYTES", str(5 * 1024 * 1024))
)
# ADR-011: lower decode ceiling and global free-disk floor.
MEDIA_MAX_IMAGE_PIXELS = int(os.getenv("MEDIA_MAX_IMAGE_PIXELS", "16000000"))
NESTFIND_MEDIA_MIN_FREE_BYTES = int(
    os.getenv("NESTFIND_MEDIA_MIN_FREE_BYTES", str(512 * 1024 * 1024))
)
MEDIA_MAX_PDF_BYTES = int(os.getenv("MEDIA_MAX_PDF_BYTES", str(5 * 1024 * 1024)))
MEDIA_MAX_PDF_PAGES = int(os.getenv("MEDIA_MAX_PDF_PAGES", "50"))
MEDIA_MAX_OOXML_UNCOMPRESSED_BYTES = int(
    os.getenv("MEDIA_MAX_OOXML_UNCOMPRESSED_BYTES", str(25 * 1024 * 1024))
)
MEDIA_MAX_OOXML_ENTRIES = int(os.getenv("MEDIA_MAX_OOXML_ENTRIES", "2000"))
# Stored-byte quotas (ADR-011).
NESTFIND_QUOTA_VERIFICATION_BYTES = int(
    os.getenv("NESTFIND_QUOTA_VERIFICATION_BYTES", str(100 * 1024 * 1024))
)
NESTFIND_QUOTA_LISTING_BYTES = int(
    os.getenv("NESTFIND_QUOTA_LISTING_BYTES", str(500 * 1024 * 1024))
)
NESTFIND_QUOTA_CHAT_BRIEF_BYTES = int(
    os.getenv("NESTFIND_QUOTA_CHAT_BRIEF_BYTES", str(100 * 1024 * 1024))
)
NESTFIND_QUOTA_CHAT_ACCOUNT_BYTES = int(
    os.getenv("NESTFIND_QUOTA_CHAT_ACCOUNT_BYTES", str(250 * 1024 * 1024))
)
# Open reservations older than this are released by reconcile_byte_reservations.
NESTFIND_QUOTA_RESERVATION_TTL_SECONDS = int(
    os.getenv("NESTFIND_QUOTA_RESERVATION_TTL_SECONDS", str(15 * 60))
)

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "noreply@nestfind.local")
PRIVACY_SUPPORT_EMAIL = os.getenv("PRIVACY_SUPPORT_EMAIL", "").strip()
if not PRIVACY_SUPPORT_EMAIL:
    if DEBUG:
        PRIVACY_SUPPORT_EMAIL = "privacy@nestfind.local"
    else:
        raise RuntimeError("PRIVACY_SUPPORT_EMAIL is required when DEBUG is false.")
EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend",
)

# Contact disclosure uses a dedicated cache alias. Deployments must provide Redis so
# counters are shared across workers; the LocMem fallback is only for local tests.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "nestfind-default",
    }
}
SECURITY_CACHE_ALIAS = "security"
SECURITY_CACHE_URL = os.getenv("SECURITY_CACHE_URL", "").strip()
if not SECURITY_CACHE_URL and not DEBUG and os.getenv("NESTFIND_TESTING") != "1":
    raise RuntimeError("SECURITY_CACHE_URL is required when DEBUG is false.")
if SECURITY_CACHE_URL:
    CACHES[SECURITY_CACHE_ALIAS] = {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": SECURITY_CACHE_URL,
        "KEY_PREFIX": "nestfind-security",
    }
else:
    CACHES[SECURITY_CACHE_ALIAS] = {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "nestfind-security-local",
    }

# Only a private Next BFF may convey the client IP. The edge must overwrite the
# configured inbound header and Django must receive the BFF from an allowlisted
# network address; otherwise rate limits use REMOTE_ADDR.
TRUSTED_BFF_IPS = {
    value.strip() for value in os.getenv("TRUSTED_BFF_IPS", "").split(",") if value.strip()
}

REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "apps.core.exception_handler.exception_handler",
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.authentication.VersionedJWTAuthentication",
    ],
    # Scoped rates on login / register / report (Arch §5; DRF instead of django-ratelimit).
    "DEFAULT_THROTTLE_RATES": {
        "login": "20/min",
        "register": "10/min",
        "report": "20/min",
        "report_account": "20/min",
        "guardian_share_ip": "30/min",
        "guardian_share_prefix": "10/min",
        "contact_account": "10/min",
        "contact_ip": "10/min",
        "password_reset_ip": "5/hour",
        "password_reset_identifier": "3/hour",
        "password_reset_confirm_ip": "10/hour",
        "listing_create": "10/day",
        "listing_photo": "50/day",
        "custom_property_type": "20/hour",
        "brief_create": "10/day",
        "chat_write": "30/min",
        "chat_poll": "60/min",
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,
}

# Django's development/server and request exception loggers can include a full
# request URL.  Capability path segments and reset query credentials are bearer
# secrets, so redact them before any configured handler receives the record.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "redact_sensitive_urls": {
            "()": "apps.core.middleware.SensitiveURLLogFilter",
        },
    },
    "formatters": {
        "safe_json": {
            "()": "apps.core.middleware.SensitiveJSONFormatter",
        },
    },
    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        "django.server": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        # NF-SEC-071: auth throttle warnings (login_account_at_cap)
        # reach the journal as redacted JSON, not via Python's lastResort handler.
        "nestfind.auth": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["redact_sensitive_urls"],
            "formatter": "safe_json",
        },
    },
}
