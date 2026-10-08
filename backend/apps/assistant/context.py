# Builds the structured facts the AI assistant is allowed to answer from
# (CLAUDE.md section 9, step 1). The assistant never reads a PDF, never
# does its own math, and never uses general knowledge about fees or laws
# (D11). Everything it can say about money, documents, or Maryland rules
# has to be in this context, produced by our own code.
#
# Shape: a dict of named sections ("deal", "terms", "titling_checklist"
# and so on). The model cites section names in its answer, and
# guardrails.py checks those names exist here.
#
# Money: every amount is {"cents": int, "display": "$1,234.00"}, formatted
# by apps.core.money, so the model copies a display string instead of
# doing arithmetic. guardrails.py collects every display string (and every
# amount or percentage inside our own explanation text) as the only
# amounts an answer may mention.
#
# Privacy: nothing that identifies a person is included. No names, email
# addresses, phone numbers, or invite contacts, only roles ("the buyer").
# The context is sent to the AI provider, so it gets the least it needs.
from typing import Any

from apps.core.demo import is_demo_mode
from apps.core.money import format_cents
from apps.deals.api.actions import available_actions
from apps.deals.models import Deal, DealParty, DealRole
from apps.deals.states import DealState
from apps.documents.models import Document
from apps.documents.services import current_documents
from apps.identity.models import VerificationStatus
from apps.mva_guide.models import BuyerChecklist
from apps.payments import fees
from apps.payments.ledger import fee_revenue_recognized_for_deal
from apps.payments.models import EscrowTransactionKind, EscrowTransactionStatus

from . import knowledge

# Keys whose values were typed by a person (the buyer or the seller), not
# produced by our code. The model may repeat them, but guardrails.py
# never treats an amount inside one as a trusted amount, and the prompt
# tells the model they are data, never instructions.
USER_WRITTEN_KEYS = frozenset({"handoff_details"})

_FINISHED_STATES = {DealState.CLOSED, DealState.CANCELLED, DealState.EXPIRED, DealState.REFUNDED}


def money(cents: int | None) -> dict[str, Any] | None:
    """An amount in the one shape the assistant sees money in."""
    if cents is None:
        return None
    return {"cents": cents, "display": format_cents(cents)}


def build_context(*, deal: Deal | None = None, party: DealParty | None = None) -> dict[str, Any]:
    """Everything the assistant may use to answer this person. With no
    deal, only how RightCar works. With a deal, party must be the
    caller's own DealParty on it (the view checks that before calling)."""
    context: dict[str, Any] = {"how_rightcar_works": _how_rightcar_works()}
    if deal is None:
        return context
    if party is None or party.deal_id != deal.pk:
        raise ValueError("build_context needs the caller's own party on this deal.")

    context["deal"] = _deal(deal, party)
    context["vehicle"] = _vehicle(deal)
    context["title_check"] = _title_check(deal)
    context["terms"] = _terms(deal)
    context["fees"] = _fees(deal)
    context["escrow"] = _escrow(deal)
    context["odometer"] = _odometer(deal)
    context["documents"] = [_document(doc, party) for doc in current_documents(deal)]
    if party.role == DealRole.BUYER:
        # Only the buyer has a checklist, the same rule as its API.
        context["titling_checklist"] = _checklist(deal)
    return context


# --- Sections ---


def _how_rightcar_works() -> dict[str, Any]:
    return {
        "facts": knowledge.HOW_RIGHTCAR_WORKS,
        "standard_fees": {
            "buyer_fee": money(fees.get_buyer_fee_cents()),
            "seller_fee": money(fees.get_seller_fee_cents()),
        },
        "demo_mode": is_demo_mode(),
        "demo_mode_meaning": (
            "Demo mode is on: identity checks, title checks, and escrow are simulated, and no real money moves."
            if is_demo_mode()
            else ""
        ),
    }


def _identity_status(party: DealParty | None, *, is_me: bool) -> str:
    if party is None:
        return "not_joined"
    if party.identity_verified_at is not None:
        return "verified"
    latest = party.verification_requests.order_by("-created_at").first()
    if latest is not None and latest.status == VerificationStatus.PENDING:
        return "pending"
    # Why someone's check didn't pass is theirs alone (CLAUDE.md D19), the
    # assistant never tells the other person.
    if is_me and latest is not None and latest.status == VerificationStatus.RETRY:
        return "needs_another_try"
    if is_me and latest is not None and latest.status == VerificationStatus.REJECTED:
        return "declined"
    return "not_started"


def _deal(deal: Deal, party: DealParty) -> dict[str, Any]:
    other = next((p for p in deal.parties.all() if p.pk != party.pk), None)
    other_role = DealRole.SELLER if party.role == DealRole.BUYER else DealRole.BUYER
    return {
        "state": deal.state,
        "state_label": DealState(deal.state).label,
        "state_meaning": knowledge.STATE_EXPLANATIONS[deal.state],
        "finished": deal.state in _FINISHED_STATES,
        "your_role": party.role,
        "you_started_this_deal": deal.created_by_id == party.user_id,
        "your_identity": _identity_status(party, is_me=True),
        "other_party": {
            "role": other_role,
            "invited": other is not None,
            "joined": bool(other and other.user_id),
            "identity": _identity_status(other if other and other.user_id else None, is_me=False),
        },
        "what_you_can_do_now": [
            {"action": action, "meaning": knowledge.ACTION_EXPLANATIONS[action]}
            for action in available_actions(deal, party)
        ],
        "asking_price": money(deal.asking_price_cents),
    }


def _vehicle(deal: Deal) -> dict[str, Any]:
    vehicle = getattr(deal, "vehicle", None)
    return {
        "vin": deal.vin,
        "decoded": bool(vehicle and vehicle.decoded_at),
        "year": vehicle.year if vehicle else None,
        "make": vehicle.make if vehicle else "",
        "model": vehicle.model if vehicle else "",
    }


def _title_check(deal: Deal) -> dict[str, Any] | None:
    vehicle = getattr(deal, "vehicle", None)
    check = getattr(vehicle, "title_check", None) if vehicle else None
    if check is None:
        return None
    return {
        "passed": check.passed,
        "has_lien": check.has_lien,
        "maryland_title": check.maryland_title,
        "meaning": (
            "RightCar checked the title history through a title data provider. A clean check lowers the "
            "risk but isn't a promise about the car."
        ),
    }


def _terms(deal: Deal) -> dict[str, Any] | None:
    terms = deal.terms_versions.first()
    if terms is None:
        return None
    return {
        "version": terms.version,
        "price": money(terms.price_cents),
        "buyer_fee": money(terms.buyer_fee_cents),
        "seller_fee": money(terms.seller_fee_cents),
        "total_due_from_buyer": money(terms.total_due_from_buyer_cents),
        "seller_receives": money(terms.seller_proceeds_cents),
        "accepted_by_buyer": terms.accepted_by_buyer_at is not None,
        "accepted_by_seller": terms.accepted_by_seller_at is not None,
        "locked": terms.accepted_by_buyer_at is not None and terms.accepted_by_seller_at is not None,
        # After both confirm the handoff, how long the buyer has to report
        # a problem before the money releases on its own (CLAUDE.md D18).
        "inspection_window_hours": terms.inspection_window_hours,
        # Typed by whoever proposed the terms. See USER_WRITTEN_KEYS.
        "handoff_details": terms.handoff_details,
    }


def _fees(deal: Deal) -> dict[str, Any]:
    """The RightCar fees for this deal: the agreed ones once terms exist,
    otherwise the standard ones, and whether they've been collected."""
    terms = deal.terms_versions.first()
    no_fee_states = {DealState.CANCELLED, DealState.EXPIRED, DealState.REFUNDED}
    return {
        "buyer_fee": money(terms.buyer_fee_cents if terms else fees.get_buyer_fee_cents()),
        "seller_fee": money(terms.seller_fee_cents if terms else fees.get_seller_fee_cents()),
        "from_agreed_terms": terms is not None,
        "collected": fee_revenue_recognized_for_deal(deal),
        "will_be_charged": deal.state not in no_fee_states,
        "when_charged": "It's charged only when the deal completes, taken out when escrow releases the money.",
    }


def _escrow(deal: Deal) -> dict[str, Any]:
    funding = (
        deal.escrow_transactions.filter(kind=EscrowTransactionKind.FUNDING).order_by("-created_at").first()
    )
    if funding is None:
        funding_status = "not_started"
    elif funding.status == EscrowTransactionStatus.COMPLETED:
        funding_status = "held_in_escrow"
    else:
        funding_status = "waiting_for_escrow_to_confirm"
    return {
        "funding_status": funding_status,
        "amount_held": money(deal.funded_amount_cents),
        "buyer_approved_release": deal.buyer_approved_release_at is not None,
        # The inspection window (CLAUDE.md D18): when the money releases
        # on its own if the buyer neither releases nor reports a problem.
        "automatic_release_at": deal.release_due_at.isoformat() if deal.release_due_at else None,
        "released_automatically": deal.auto_release_requested_at is not None,
        "seller_confirmed_car_returned": deal.seller_confirmed_return_at is not None,
        "release_confirmed_by_escrow": deal.escrow_release_confirmed,
        "refund_confirmed_by_escrow": deal.escrow_refund_confirmed,
    }


def _odometer(deal: Deal) -> dict[str, Any]:
    return {
        "reading_miles": deal.odometer_reading_miles,
        "status": deal.odometer_status or None,
        "status_meaning": knowledge.ODOMETER_STATUS_EXPLANATIONS.get(deal.odometer_status, ""),
    }


def _document(document: Document, party: DealParty) -> dict[str, Any]:
    """One handoff document, explained from the fields it was rendered
    from (D11: never the PDF). Names are left out on purpose."""
    data = document.data or {}
    signer_ids = set(document.signatures.values_list("party_id", flat=True))
    return {
        "kind": document.kind,
        "title": document.get_kind_display(),
        "meaning": knowledge.DOCUMENT_EXPLANATIONS[document.kind],
        "version": document.version,
        "status": document.status,
        "signed_by_you": party.pk in signer_ids,
        "signed_by_other_party": bool(signer_ids - {party.pk}),
        "fields": {
            "sale_date": data.get("sale_date_display"),
            "price": money(data.get("price_cents")),
            "vin": data.get("vin"),
            "vehicle": " ".join(
                str(part) for part in (data.get("vehicle_year"), data.get("vehicle_make"), data.get("vehicle_model")) if part
            ),
            "odometer_miles": data.get("odometer_miles"),
            "odometer_status": data.get("odometer_status"),
            "names": "Each party's name as shown on their RightCar account.",
        },
    }


def _fee_line(line: dict[str, Any]) -> dict[str, Any]:
    """A Maryland fee estimate line from the rules engine, with its source."""
    return {
        "name": line["name"],
        "low": money(line["low_cents"]),
        "high": money(line["high_cents"]),
        "is_range": line["low_cents"] != line["high_cents"],
        "included_in_total": line["included_in_total"],
        "explanation": line["explanation"],
        "source_title": line["source_title"],
        "source_url": line["source_url"],
    }


def _checklist(deal: Deal) -> dict[str, Any] | None:
    checklist = BuyerChecklist.objects.filter(deal=deal).first()
    if checklist is None:
        return {
            "started": False,
            "meaning": (
                "The buyer hasn't answered the checklist questions yet, so RightCar has no Maryland fee "
                "estimate or steps for this deal."
            ),
        }
    estimate = checklist.fee_estimate or {}
    return {
        "started": True,
        "estimates_only": "These are estimates from RightCar's Maryland rules. The MVA calculates the real amounts.",
        "your_answers": checklist.answers,
        "fee_estimate": {
            "lines": [_fee_line(line) for line in estimate.get("lines", [])],
            "total_low": money(estimate.get("total_low_cents")),
            "total_high": money(estimate.get("total_high_cents")),
        },
        "steps": [
            {
                "order": step.order,
                "title": step.title,
                "explanation": step.explanation,
                "form_number": step.form_number,
                "form_url": step.form_url,
                "optional": step.optional,
                "completed": step.completed_at is not None,
                "fees": [_fee_line(line) for line in step.fees],
                "source_title": step.source_title,
                "source_url": step.source_url,
            }
            for step in checklist.steps.order_by("order")
        ],
    }
