# Step-up authentication for money actions (CLAUDE.md section 8): right
# before funding escrow or releasing funds, the buyer proves it's really
# them again with a passkey (or an authenticator code as the fallback),
# even though they're already signed in. A phone left unlocked on a car
# seat shouldn't be enough to move $30,000.
#
# A successful step-up is remembered in the session for 5 minutes, and
# only for the one deal it was done for. Stepping up on deal A never
# unlocks a money action on deal B.
from datetime import datetime, timedelta

from django.utils import timezone

STEP_UP_VALID_FOR = timedelta(minutes=5)
_SESSION_KEY = "step_up_by_deal"


class StepUpRequired(Exception):
    """The caller needs a fresh step-up for this deal before the action
    can run. apps.core.api turns this into a 403 with the code
    "step_up_required", which the frontend answers by opening its
    step-up dialog."""


def record_step_up(*, session, deal_id) -> None:
    """Called after a passkey or authenticator code was verified for this
    deal. Stores an ISO timestamp, since sessions hold JSON."""
    by_deal = dict(session.get(_SESSION_KEY, {}))
    by_deal[str(deal_id)] = timezone.now().isoformat()
    session[_SESSION_KEY] = by_deal


def has_recent_step_up(*, session, deal_id) -> bool:
    stamp = session.get(_SESSION_KEY, {}).get(str(deal_id))
    if not stamp:
        return False
    try:
        stepped_up_at = datetime.fromisoformat(stamp)
    except ValueError:
        return False
    return timezone.now() - stepped_up_at <= STEP_UP_VALID_FOR


def require_step_up(*, session, deal_id) -> None:
    """Raises StepUpRequired unless this session stepped up for this deal
    within the last 5 minutes."""
    if not has_recent_step_up(session=session, deal_id=deal_id):
        raise StepUpRequired("For your security, confirm it's you before moving money.")
