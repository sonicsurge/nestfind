import logging

from apps.core.middleware import SensitiveURLLogFilter, redact_sensitive_url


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
