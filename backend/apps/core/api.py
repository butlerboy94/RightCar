# Shared API plumbing for every app's endpoints: one exception handler
# that turns the service layer's own errors into plain-language 4xx
# responses (CLAUDE.md section 17 rule 4: UI copy is human), and a helper
# for reading the caller's IP for the consent log (CLAUDE.md section 8).
#
# The service layer deliberately raises its own exception types (a guard
# refusing a move, a document that can't be signed yet) rather than DRF
# ones, so the same functions work from Celery tasks, admin actions, and
# tests. This is the single place that decides what each one means over
# HTTP.
from importlib import import_module
from typing import Any

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

# (dotted path, HTTP status, machine-readable code). Imported lazily by
# path so apps.core, which every app depends on, never imports any of
# them back at module load time.
_SERVICE_ERRORS: list[tuple[str, int, str]] = [
    # The move isn't allowed right now: the deal is in the wrong state,
    # or the other party hasn't done their part yet.
    ("apps.deals.transitions.TransitionError", status.HTTP_409_CONFLICT, "invalid_state"),
    ("apps.deals.guards.GuardError", status.HTTP_409_CONFLICT, "not_ready"),
    ("apps.deals.services.DealActionError", status.HTTP_409_CONFLICT, "not_allowed"),
    ("apps.documents.services.DocumentError", status.HTTP_409_CONFLICT, "document_error"),
    ("apps.mva_guide.interview.InterviewError", status.HTTP_400_BAD_REQUEST, "invalid_answer"),
    # A passkey or authenticator code that didn't check out.
    ("apps.accounts.passkeys.PasskeyError", status.HTTP_400_BAD_REQUEST, "passkey_failed"),
    ("apps.accounts.totp.TOTPError", status.HTTP_400_BAD_REQUEST, "code_failed"),
    # Access problems.
    ("apps.accounts.step_up.StepUpRequired", status.HTTP_403_FORBIDDEN, "step_up_required"),
    ("apps.documents.storage.DocumentAccessDenied", status.HTTP_403_FORBIDDEN, "forbidden"),
    # The AI assistant's model couldn't be reached.
    ("apps.assistant.client.AssistantUnavailable", status.HTTP_503_SERVICE_UNAVAILABLE, "assistant_unavailable"),
    # CLAUDE.md section 5.5: a reused idempotency key with a different body.
    (
        "apps.core.idempotency.IdempotencyConflict",
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        "idempotency_key_reused",
    ),
]


def _load(path: str) -> type[Exception]:
    module_path, name = path.rsplit(".", 1)
    return getattr(import_module(module_path), name)


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """DRF's handler first (validation errors, auth, 404s), then our own
    service errors. Anything else stays a 500, which Sentry reports."""
    response = drf_exception_handler(exc, context)
    if response is not None:
        return response
    for path, http_status, code in _SERVICE_ERRORS:
        if isinstance(exc, _load(path)):
            return Response({"detail": str(exc), "code": code}, status=http_status)
    return None


def client_ip(request) -> str | None:
    """The caller's IP address for the consent log. Behind the Next.js
    proxy (CLAUDE.md D15) the direct peer is the proxy, so the first
    X-Forwarded-For entry is the browser. TODO(verify) before launch:
    only trust X-Forwarded-For from our own proxy, once the production
    network layout is known, or a client can spoof this value."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None
