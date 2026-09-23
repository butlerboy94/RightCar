# Always passes clean: no lien, a Maryland title, seller confirmed.
# Exists to exercise the vehicle_verified guard honestly until an
# NMVTIS-approved provider is chosen (CLAUDE.md D10, section 4).
from .title_base import TitleCheckAdapter


class MockTitleCheckAdapter(TitleCheckAdapter):
    def check(self, vin: str) -> dict:
        return {
            "passed": True,
            "has_lien": False,
            "maryland_title": True,
            "seller_name_matches_identity": True,
        }
