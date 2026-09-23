from django.conf import settings

from .base import IdentityAdapter
from .mock import MockIdentityAdapter

__all__ = ["IdentityAdapter", "get_identity_adapter"]


def get_identity_adapter() -> IdentityAdapter:
    if settings.IDENTITY_ADAPTER == "mock":
        return MockIdentityAdapter()
    raise NotImplementedError(
        f"No identity adapter implemented for IDENTITY_ADAPTER={settings.IDENTITY_ADAPTER!r} yet."
    )
