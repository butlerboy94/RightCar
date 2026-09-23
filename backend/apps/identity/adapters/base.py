# One interface, a mock and eventually a real implementation behind it
# (CLAUDE.md D10). Business logic asks the factory (__init__.py) for
# whichever adapter settings.IDENTITY_ADAPTER selects, never imports a
# specific provider directly (CLAUDE.md section 17 rule 10).
from abc import ABC, abstractmethod

from apps.identity.models import VerificationRequest


class IdentityAdapter(ABC):
    @abstractmethod
    def start_verification(self, verification_request: VerificationRequest) -> str:
        """Starts verification with the provider, returns their
        reference ID. An outbound call, only ever invoked from
        apps.integrations.tasks.sweep_outbox, never from a request
        handler or from transition() (CLAUDE.md section 17 rule 8)."""
