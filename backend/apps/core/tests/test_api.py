# The shared exception handler maps service errors by dotted path, so a
# renamed or moved exception class would only break at the moment that
# error is raised in production. This catches it at test time instead.
from apps.core.api import _SERVICE_ERRORS, _load


def test_every_mapped_service_error_exists():
    for path, _status, _code in _SERVICE_ERRORS:
        assert issubclass(_load(path), Exception), path
