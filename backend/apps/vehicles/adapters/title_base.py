from abc import ABC, abstractmethod


class TitleCheckAdapter(ABC):
    @abstractmethod
    def check(self, vin: str) -> dict:
        """Returns {"passed": bool, "has_lien": bool, "maryland_title":
        bool, "seller_name_matches_identity": bool}. That last field is a
        v1 simplification, a real provider would return the title's
        registered owner name, which we'd compare against the seller's
        verified identity ourselves, no such comparison is modeled yet
        since DealParty doesn't store a verified legal name (CLAUDE.md
        section 18 territory once accounts/identity model that)."""
