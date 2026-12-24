"""Serializer fields that several apps share."""

from rest_framework import serializers


class CheckedJSONField(serializers.JSONField):
    """JSON without null characters, which PostgreSQL cannot store.

    Text fields already refuse them. This field also looks inside lists and objects.
    """

    default_error_messages = {
        "null_characters_not_allowed": "Null characters are not allowed."
    }

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        waiting = [value]
        while waiting:
            item = waiting.pop()
            if isinstance(item, dict):
                waiting.extend(item.keys())
                waiting.extend(item.values())
            elif isinstance(item, list):
                waiting.extend(item)
            elif isinstance(item, str) and "\x00" in item:
                self.fail("null_characters_not_allowed")
        return value
