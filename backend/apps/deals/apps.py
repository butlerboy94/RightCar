from django.apps import AppConfig


class DealsConfig(AppConfig):
    """The heart of the app: the deal state machine. States, guards, and
    transitions live here, see CLAUDE.md section 6. State only ever
    changes through transitions.py::transition(), never anywhere else."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.deals"
