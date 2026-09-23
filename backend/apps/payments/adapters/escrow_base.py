# One interface, a mock today and a real escrow partner once one is
# chosen (CLAUDE.md D3, D10, section 18: not chosen yet). Every method
# takes the EscrowTransaction it's fulfilling, not raw deal/amount
# arguments, so it has a row to correlate the eventual webhook back to.
from abc import ABC, abstractmethod

from apps.payments.models import EscrowTransaction


class EscrowAdapter(ABC):
    @abstractmethod
    def create_funding_transaction(self, transaction: EscrowTransaction) -> str:
        """Asks the escrow partner to set up funding for this deal
        (in reality, likely a hosted payment link the buyer completes
        separately). Returns their reference ID."""

    @abstractmethod
    def release_funds(self, transaction: EscrowTransaction) -> str:
        """Asks the escrow partner to release held funds to the seller.
        Returns their reference ID."""

    @abstractmethod
    def refund_funds(self, transaction: EscrowTransaction) -> str:
        """Asks the escrow partner to return held funds to the buyer.
        Returns their reference ID."""
