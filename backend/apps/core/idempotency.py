# The retry-safe helper for money actions (CLAUDE.md section 5.5), the
# IdempotencyKey model itself lives in models.py, see its docstring for
# why. The frontend creates a UUID when a
# money-action drawer opens and resends the same key on every retry, so
# a dropped connection in a parking lot never double-funds or
# double-releases a deal. This is a second layer of protection, the
# state machine's row lock (apps.deals.transitions.transition()) is the
# first, and it stays correct even if this layer were skipped entirely.
#
# Not yet wired to a DRF view or decorator: apps/deals/api/ doesn't exist
# until build step 7 needs it (CLAUDE.md section 16), build step 4 only
# needs run_idempotent() to exist and be correct, called directly by
# whichever view eventually wraps it.
import hashlib
import json
from collections.abc import Callable
from typing import Any

from django.db import IntegrityError, transaction

from apps.core.models import IdempotencyKey


class IdempotencyConflict(Exception):
    """The same key was reused for a different request body. CLAUDE.md
    section 5.5: the caller should turn this into a 422 response."""


def _hash_request(data: Any) -> str:
    canonical = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def run_idempotent(*, user, action: str, key: str, request_data: Any, compute: Callable[[], Any]) -> Any:
    """Runs compute() at most once per (user, action, key). Same key, same
    request_data: returns the stored response without running compute()
    again. Same key, different request_data: raises IdempotencyConflict.
    Keys don't expire here (CLAUDE.md section 5.5 says 24 hours), a
    cleanup task lands wherever apps.deals.tasks's expiration sweep does,
    once per-state timeouts are decided (CLAUDE.md section 18)."""
    request_hash = _hash_request(request_data)

    existing = IdempotencyKey.objects.filter(user=user, action=action, key=key).first()
    if existing is not None:
        if existing.request_hash != request_hash:
            raise IdempotencyConflict(f"Idempotency key {key!r} was already used for a different request.")
        return existing.response

    response = compute()
    try:
        # atomic() is a real savepoint here, not just a try/except:
        # Postgres poisons the whole enclosing transaction after any
        # error, including a caught IntegrityError, so the .get() below
        # would otherwise itself fail (apps/integrations/webhooks/ingest.py
        # hit exactly this, see docs/BUILD_LOG.md).
        with transaction.atomic():
            IdempotencyKey.objects.create(
                user=user, action=action, key=key, request_hash=request_hash, response=response
            )
    except IntegrityError:
        # Lost a race with a concurrent identical request, whichever
        # committed first wins, use its stored response instead of ours.
        existing = IdempotencyKey.objects.get(user=user, action=action, key=key)
        if existing.request_hash != request_hash:
            raise IdempotencyConflict(
                f"Idempotency key {key!r} was already used for a different request."
            ) from None
        return existing.response
    return response
