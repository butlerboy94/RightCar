# CLAUDE.md section 5.5: same key + same body returns the stored
# response without re-running, same key + different body is a conflict,
# and a bare double-call still only computes once.
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model

from apps.core.idempotency import IdempotencyConflict, run_idempotent
from apps.core.models import IdempotencyKey

pytestmark = pytest.mark.django_db


def make_user():
    User = get_user_model()
    return User.objects.create_user(email=f"user-{User.objects.count() + 1}@example.com")


def test_same_key_same_body_runs_compute_once():
    user = make_user()
    calls = []

    def compute():
        calls.append(1)
        return {"result": "ok"}

    first = run_idempotent(user=user, action="fund", key="abc", request_data={"amount": 100}, compute=compute)
    second = run_idempotent(user=user, action="fund", key="abc", request_data={"amount": 100}, compute=compute)

    assert first == {"result": "ok"}
    assert second == {"result": "ok"}
    assert len(calls) == 1


def test_same_key_different_body_raises_conflict():
    user = make_user()
    run_idempotent(user=user, action="fund", key="abc", request_data={"amount": 100}, compute=lambda: {"ok": True})

    with pytest.raises(IdempotencyConflict):
        run_idempotent(
            user=user, action="fund", key="abc", request_data={"amount": 200}, compute=lambda: {"ok": True}
        )


def test_different_action_or_user_is_a_different_key_space():
    user_a = make_user()
    user_b = make_user()

    run_idempotent(user=user_a, action="fund", key="abc", request_data={}, compute=lambda: {"who": "a-fund"})
    # Same key, different action: independent.
    release_result = run_idempotent(
        user=user_a, action="release", key="abc", request_data={}, compute=lambda: {"who": "a-release"}
    )
    # Same key and action, different user: independent.
    other_user_result = run_idempotent(
        user=user_b, action="fund", key="abc", request_data={}, compute=lambda: {"who": "b-fund"}
    )

    assert release_result == {"who": "a-release"}
    assert other_user_result == {"who": "b-fund"}


def test_losing_a_race_returns_the_winners_response_not_an_error():
    """The upfront existence check can't see a row a concurrent request
    is creating right now, this simulates exactly that by forcing the
    existence check to (falsely) report nothing, so run_idempotent falls
    through to .create() and hits a real IntegrityError against a row
    that already exists, the code path that turned out to poison the
    whole transaction under Postgres, see ingest_webhook's identical bug
    in docs/BUILD_LOG.md."""
    user = make_user()
    IdempotencyKey.objects.create(
        user=user,
        action="fund",
        key="raced",
        request_hash=run_idempotent.__globals__["_hash_request"]({"amount": 100}),
        response={"who": "the-winner"},
    )

    # Patches the MANAGER's filter (IdempotencyKey.objects.filter), the
    # only thing run_idempotent's upfront existence check calls. get()'s
    # own internal filtering happens on a QuerySet instance instead, a
    # different method entirely, so the fallback lookup in the except
    # branch is unaffected and can find the real pre-created row.
    def lie_about_existing(*args, **kwargs):
        return IdempotencyKey.objects.none()

    with patch.object(IdempotencyKey.objects, "filter", side_effect=lie_about_existing):
        result = run_idempotent(
            user=user, action="fund", key="raced", request_data={"amount": 100}, compute=lambda: {"who": "me"}
        )

    assert result == {"who": "the-winner"}
