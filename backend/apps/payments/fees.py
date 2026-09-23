# The only place fee amounts get read. CLAUDE.md section 7 rule 5: fee
# amounts come from settings, read through this file, never typed
# elsewhere. Ledger posting logic (build step 3) lands alongside this.
from django.conf import settings


def get_buyer_fee_cents() -> int:
    return settings.BUYER_FEE_CENTS


def get_seller_fee_cents() -> int:
    return settings.SELLER_FEE_CENTS
