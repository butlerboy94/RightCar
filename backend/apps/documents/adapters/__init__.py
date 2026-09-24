# Adapter factory: business logic asks for "the e-signature adapter" and
# never imports a specific provider (CLAUDE.md D10, section 17 rule 10).
from django.conf import settings

from .esign_base import ESignAdapter
from .esign_builtin import BuiltinESignAdapter

__all__ = ["ESignAdapter", "get_esign_adapter"]


def get_esign_adapter() -> ESignAdapter:
    if settings.ESIGN_ADAPTER == "builtin":
        return BuiltinESignAdapter()
    raise NotImplementedError(
        f"No e-signature adapter implemented for ESIGN_ADAPTER={settings.ESIGN_ADAPTER!r} yet."
    )
