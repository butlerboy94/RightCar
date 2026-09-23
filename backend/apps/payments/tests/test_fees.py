# fees.py just reads settings, but it is the ONLY place allowed to
# (CLAUDE.md section 7 rule 5), so prove it actually reflects settings
# rather than a hardcoded value.
from apps.payments.fees import get_buyer_fee_cents, get_seller_fee_cents


def test_fees_come_from_settings_not_a_literal(settings):
    settings.BUYER_FEE_CENTS = 11_111
    settings.SELLER_FEE_CENTS = 22_222

    assert get_buyer_fee_cents() == 11_111
    assert get_seller_fee_cents() == 22_222
