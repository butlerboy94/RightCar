# Invite links: how the second person joins a deal. The creator gets a
# link to send however they like (text, Facebook Marketplace chat), and
# whoever opens it and signs in becomes the other party.
#
# The link carries a Django-signed token naming the invited DealParty,
# valid for 7 days. It's signed, not encrypted, so the party id inside is
# readable, which is fine: it's a random UUID and the signature stops it
# being changed. Once someone claims the party, the same link does
# nothing for anyone else, so a forwarded or leaked link can't take over
# a deal someone already joined.
#
# TODO(before launch): delivery is copy-and-share only. Sending the link
# by email or SMS lands with the notification adapters (CLAUDE.md
# section 12, apps/notifications/).
from django.conf import settings
from django.core import signing
from django.db import transaction

from .models import DealEvent, DealParty
from .services import DealActionError
from .states import DealState

INVITE_VALID_FOR_SECONDS = 7 * 24 * 60 * 60
_SALT = "rightcar.deals.invite"


def make_invite_token(party: DealParty) -> str:
    return signing.dumps({"p": str(party.id)}, salt=_SALT, compress=True)


def invite_url(party: DealParty) -> str:
    """The full link to share. Points at the frontend's /join/ page."""
    return f"{settings.FRONTEND_ORIGIN}/join/{make_invite_token(party)}"


def party_for_token(token: str) -> DealParty:
    """The invited party a token names, or DealActionError if the link is
    broken or older than 7 days."""
    try:
        data = signing.loads(token, salt=_SALT, max_age=INVITE_VALID_FOR_SECONDS)
    except signing.SignatureExpired as exc:
        raise DealActionError("This invite link has expired. Ask for a new one.") from exc
    except signing.BadSignature as exc:
        raise DealActionError("This invite link isn't valid.") from exc
    party = DealParty.objects.select_related("deal").filter(pk=data.get("p")).first()
    if party is None:
        raise DealActionError("This invite link isn't valid.")
    return party


def invite_preview(*, token: str, user) -> dict:
    """What someone sees when they open an invite link, before they have
    an account (CLAUDE.md D17: looking never needs an account, joining
    does). Works signed out, so it shares only what the invited person
    needs to decide: the car's VIN, the asking price, the first name of
    whoever invited them, and which side they'd be on.

    Once the link has been claimed, it shows those details only to the
    person who claimed it. A forwarded link tells anyone else nothing
    beyond "already taken"."""
    party = party_for_token(token)
    deal = party.deal
    viewer_id = getattr(user, "pk", None) if getattr(user, "is_authenticated", False) else None
    open_states = (DealState.CREATED, DealState.INVITED)

    if viewer_id is not None and deal.created_by_id == viewer_id:
        status = "own_link"
    elif party.user_id is not None:
        status = "joined" if party.user_id == viewer_id else "taken"
    elif deal.state not in open_states:
        status = "closed"
    else:
        status = "open"

    preview: dict = {"status": status, "deal_id": None, "details": None}
    if status in ("open", "joined", "own_link"):
        preview["details"] = {
            "vin": deal.vin,
            "asking_price_cents": deal.asking_price_cents,
            "invited_by_first_name": deal.created_by.get_short_name(),
            "your_role": party.role,
        }
    if status in ("joined", "own_link"):
        preview["deal_id"] = deal.id
    return preview


def claim_invite(*, token: str, user, ip_address: str | None = None) -> DealParty:
    """Makes the signed-in user the invited party. Opening your own link
    again is fine and changes nothing."""
    party = party_for_token(token)
    with transaction.atomic():
        party = DealParty.objects.select_for_update().select_related("deal").get(pk=party.pk)
        if party.user_id == user.pk:
            return party
        if party.user_id is not None:
            raise DealActionError("Someone has already joined this deal with this link.")
        if party.deal.parties.filter(user=user).exists():
            raise DealActionError("You're already on this deal. The link is for the other person.")
        party.user = user
        party.save(update_fields=["user", "updated_at"])
        DealEvent.objects.create(
            deal=party.deal,
            event_type="party_joined",
            actor=user,
            from_state=party.deal.state,
            to_state=party.deal.state,
            data={"role": party.role},
            ip_address=ip_address,
        )
    return party
