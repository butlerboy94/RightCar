# Every endpoint that checks a code or a passkey is rate limited, so a
# 6-digit authenticator code can't be brute-forced. Tests normally run
# with a rate nobody hits (config/settings/test.py), this one puts a
# tiny limit back to check the throttle is actually wired up.
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

pytestmark = pytest.mark.django_db


def test_authenticator_login_is_throttled(monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"auth": "3/min"})
    cache.clear()
    client = APIClient()
    statuses = [
        client.post("/api/auth/totp/login/", {"email": "x@example.com", "code": "000000"}, format="json").status_code
        for _ in range(4)
    ]
    cache.clear()
    assert statuses == [400, 400, 400, 429]
