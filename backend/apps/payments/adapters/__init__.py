from django.conf import settings

from .escrow_base import EscrowAdapter
from .escrow_mock import MockEscrowAdapter

__all__ = ["EscrowAdapter", "get_escrow_adapter"]


def get_escrow_adapter() -> EscrowAdapter:
    if settings.ESCROW_ADAPTER == "mock":
        return MockEscrowAdapter()
    raise NotImplementedError(
        f"No escrow adapter implemented for ESCROW_ADAPTER={settings.ESCROW_ADAPTER!r} yet."
    )
