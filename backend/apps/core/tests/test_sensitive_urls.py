import json
import logging

from apps.core.middleware import (
    SensitiveJSONFormatter,
    SensitiveURLLogFilter,
    redact_sensitive_url,
)


def test_redact_sensitive_url_hides_guardian_capability_and_reset_credentials():
    value = (
        "GET /api/v1/public/brief-share/guardian-secret?uid=user-id&token=reset-secret "
        "HTTP/1.1"
    )
    redacted = redact_sensitive_url(value)
    assert "guardian-secret" not in redacted
    assert "reset-secret" not in redacted
    assert "/brief-share/[REDACTED]" in redacted


def test_log_filter_redacts_rendered_message_before_handler_receives_it():
    record = logging.LogRecord(
        "django.server",
        logging.INFO,
        __file__,
        1,
        "GET /brief-share/%s?token=%s",
        ("guardian-secret", "reset-secret"),
        None,
    )
    assert SensitiveURLLogFilter().filter(record) is True
    assert "guardian-secret" not in record.getMessage()
    assert "reset-secret" not in record.getMessage()


def test_safe_json_formatter_omits_exception_detail_after_url_redaction():
    record = logging.LogRecord(
        "django.request",
        logging.ERROR,
        __file__,
        1,
        "GET /brief-share/%s?token=%s",
        ("guardian-secret", "reset-secret"),
        (ValueError, ValueError("chat content must not be logged"), None),
    )
    SensitiveURLLogFilter().filter(record)
    rendered = json.loads(SensitiveJSONFormatter().format(record))
    assert rendered["exception_type"] == "ValueError"
    assert "guardian-secret" not in rendered["message"]
    assert "reset-secret" not in rendered["message"]
    assert "chat content" not in json.dumps(rendered)
