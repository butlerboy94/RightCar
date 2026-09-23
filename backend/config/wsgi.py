# WSGI entrypoint for Gunicorn (sync workers, CLAUDE.md D7: we poll
# instead of streaming, so there is no need for an ASGI server).
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

application = get_wsgi_application()
