from django.conf import settings

from .title_base import TitleCheckAdapter
from .title_mock import MockTitleCheckAdapter
from .vin_base import VinDecodeAdapter
from .vin_nhtsa import NhtsaVinDecodeAdapter

__all__ = ["TitleCheckAdapter", "VinDecodeAdapter", "get_title_check_adapter", "get_vin_decode_adapter"]


def get_vin_decode_adapter() -> VinDecodeAdapter:
    # Not settings-driven: NHTSA vPIC is free and real from day one
    # (CLAUDE.md section 4), there is no mock/real switch for it.
    return NhtsaVinDecodeAdapter()


def get_title_check_adapter() -> TitleCheckAdapter:
    if settings.TITLE_ADAPTER == "mock":
        return MockTitleCheckAdapter()
    raise NotImplementedError(
        f"No title check adapter implemented for TITLE_ADAPTER={settings.TITLE_ADAPTER!r} yet."
    )
