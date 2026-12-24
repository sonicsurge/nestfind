"""Turn refused rules into API answers, in one place."""

from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler as default_handler

from apps.core.errors import RuleError


def exception_handler(exc, context):
    if isinstance(exc, RuleError):
        refusal = APIException(str(exc))
        refusal.status_code = exc.status_code
        return default_handler(refusal, context)
    return default_handler(exc, context)
