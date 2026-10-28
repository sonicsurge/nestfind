from django.apps import AppConfig


class LifecycleConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.lifecycle"

    def ready(self):
        # Register once Django has loaded the file-owning models.
        from . import signals  # noqa: F401
