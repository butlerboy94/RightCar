# Demo mode: true whenever any money- or identity-critical service is
# still a mock (CLAUDE.md section 17 rule 14: "Anything simulated must say
# so in the UI while demo mode is on"). Derived from the adapter settings
# rather than a separate flag, so it can never be switched off while a
# mock is actually still running.
from django.conf import settings

# The adapters whose mock versions make a deal "not real". The e-signature
# adapter is left out on purpose: the built-in signer is a real
# implementation, not a mock.
_CRITICAL_ADAPTER_SETTINGS = ("IDENTITY_ADAPTER", "TITLE_ADAPTER", "ESCROW_ADAPTER")


def is_demo_mode() -> bool:
    return any(getattr(settings, name) == "mock" for name in _CRITICAL_ADAPTER_SETTINGS)
