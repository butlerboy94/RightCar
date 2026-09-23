#!/usr/bin/env python
"""Django's command-line utility. Defaults to the dev settings module so a
bare `python manage.py runserver` works locally without extra setup, real
environments always set DJANGO_SETTINGS_MODULE explicitly."""
import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Is it installed and available on your "
            "PYTHONPATH environment variable? Did you forget to activate a "
            "virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
