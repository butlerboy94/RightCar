# apps.assistant.context: the only facts the assistant may answer from
# (CLAUDE.md section 9). Checks that every state, action, and document has
# an explanation, that money always arrives formatted by our own code,
# that the context is plain JSON, and that nothing identifying a person
# is ever sent to the AI provider.
import json

import pytest

from apps.assistant import knowledge
from apps.assistant.context import build_context
from apps.core.money import format_cents
from apps.deals.api.actions import ALL_ACTIONS
from apps.deals.models import DealRole
from apps.deals.states import DealState
from apps.deals.tests.builders import build_deal_at
from apps.documents.models import DocumentKind
from apps.mva_guide import interview
from apps.mva_guide.tests.conftest import DEFAULT_ANSWERS, TITLING_DATE

pytestmark = pytest.mark.django_db

CHECKPOINTS = [
    "created",
    "invited",
    "parties_verified",
    "vehicle_verified",
    "terms_agreed",
    "funded",
    "documents_signed",
    "handoff_confirmed",
    "closed",
]


def _party(deal, role):
    return deal.parties.get(role=role)


# --- Coverage of our own explanations ---


def test_every_state_action_and_document_is_explained():
    # Adding a state, action, or document without explaining it here would
    # leave the assistant with nothing to say (CLAUDE.md section 6.4).
    assert set(knowledge.STATE_EXPLANATIONS) == set(DealState.values)
    assert set(knowledge.ACTION_EXPLANATIONS) == set(ALL_ACTIONS)
    assert set(knowledge.DOCUMENT_EXPLANATIONS) == set(DocumentKind.values)


def test_no_explanation_promises_a_guarantee():
    # D13: never "guarantee".
    text = json.dumps(
        [
            knowledge.STATE_EXPLANATIONS,
            knowledge.ACTION_EXPLANATIONS,
            knowledge.DOCUMENT_EXPLANATIONS,
            knowledge.ODOMETER_STATUS_EXPLANATIONS,
            knowledge.HOW_RIGHTCAR_WORKS,
        ]
    )
    assert "guarantee" not in text.lower()


# --- Without a deal ---


def test_without_a_deal_only_how_rightcar_works(settings):
    settings.BUYER_FEE_CENTS = 12_300
    context = build_context()
    assert list(context) == ["how_rightcar_works"]
    # Fees come from settings through apps.payments.fees, formatted by us.
    assert context["how_rightcar_works"]["standard_fees"]["buyer_fee"] == {"cents": 12_300, "display": "$123.00"}


# --- With a deal ---


@pytest.mark.parametrize("state", CHECKPOINTS)
def test_builds_plain_json_at_every_checkpoint(state):
    deal, _terms = build_deal_at(state)
    # In "created" the seller hasn't been invited, so only the buyer exists.
    for party in deal.parties.all():
        role = party.role
        context = build_context(deal=deal, party=party)
        # Plain JSON, no default= fallback: this goes to the AI provider as is.
        json.dumps(context)
        assert context["deal"]["state"] == state
        assert context["deal"]["state_meaning"] == knowledge.STATE_EXPLANATIONS[state]
        assert context["deal"]["your_role"] == role


def test_money_is_always_formatted_by_our_code():
    deal, terms = build_deal_at("terms_agreed")
    context = build_context(deal=deal, party=_party(deal, DealRole.BUYER))
    total = context["terms"]["total_due_from_buyer"]
    assert total == {
        "cents": terms.total_due_from_buyer_cents,
        "display": format_cents(terms.total_due_from_buyer_cents),
    }
    assert context["terms"]["seller_receives"]["cents"] == terms.seller_proceeds_cents
    assert context["fees"]["from_agreed_terms"] is True
    assert context["fees"]["collected"] is False


def test_what_you_can_do_now_matches_the_deal_api():
    deal, _terms = build_deal_at("terms_agreed")
    buyer = build_context(deal=deal, party=_party(deal, DealRole.BUYER))
    seller = build_context(deal=deal, party=_party(deal, DealRole.SELLER))
    assert [a["action"] for a in buyer["deal"]["what_you_can_do_now"]] == ["fund", "cancel"]
    assert [a["action"] for a in seller["deal"]["what_you_can_do_now"]] == ["cancel"]


def test_documents_are_explained_from_their_fields_without_names():
    deal, terms = build_deal_at("documents_signed")
    context = build_context(deal=deal, party=_party(deal, DealRole.SELLER))
    kinds = {doc["kind"] for doc in context["documents"]}
    assert kinds == set(DocumentKind.values)
    bill = next(doc for doc in context["documents"] if doc["kind"] == DocumentKind.BILL_OF_SALE)
    assert bill["fields"]["price"]["display"] == format_cents(terms.price_cents)
    assert bill["fields"]["odometer_miles"] == 42_000
    assert bill["signed_by_you"] and bill["signed_by_other_party"]
    assert "seller_name" not in bill["fields"] and "buyer_name" not in bill["fields"]


def test_nothing_identifying_a_person_is_included():
    deal, _terms = build_deal_at("documents_signed")
    for role in (DealRole.BUYER, DealRole.SELLER):
        text = json.dumps(build_context(deal=deal, party=_party(deal, role)))
        for party in deal.parties.all():
            assert party.user.email not in text
            assert party.user.full_name not in text
        # The invite contact the creator typed.
        assert "seller@example.com" not in text


def test_refuses_a_party_from_another_deal():
    deal, _ = build_deal_at("created")
    other_deal, _ = build_deal_at("created")
    with pytest.raises(ValueError):
        build_context(deal=deal, party=_party(other_deal, DealRole.BUYER))


def test_fees_are_not_charged_on_a_cancelled_deal():
    from apps.deals import services

    deal, _terms = build_deal_at("vehicle_verified")
    deal = services.cancel_deal(deal=deal)
    context = build_context(deal=deal, party=_party(deal, DealRole.BUYER))
    assert context["deal"]["finished"] is True
    assert context["fees"]["will_be_charged"] is False


# --- The buyer's titling checklist ---


def test_only_the_buyer_gets_the_checklist(closed_deal, buyer):
    seller_context = build_context(deal=closed_deal, party=_party(closed_deal, DealRole.SELLER))
    assert "titling_checklist" not in seller_context
    buyer_context = build_context(deal=closed_deal, party=_party(closed_deal, DealRole.BUYER))
    assert buyer_context["titling_checklist"]["started"] is False


def test_checklist_fees_come_from_the_rules_engine_with_sources(closed_deal, buyer):
    checklist = interview.generate_checklist(
        deal=closed_deal, user=buyer, answers=DEFAULT_ANSWERS, titling_date=TITLING_DATE
    )
    context = build_context(deal=closed_deal, party=_party(closed_deal, DealRole.BUYER))
    section = context["titling_checklist"]
    assert section["started"] is True
    assert section["fee_estimate"]["total_low"]["cents"] == checklist.fee_estimate["total_low_cents"]
    lines = section["fee_estimate"]["lines"]
    assert lines and all(line["source_url"].startswith("https://") for line in lines)
    assert all(line["low"]["display"] == format_cents(line["low"]["cents"]) for line in lines)
    assert len(section["steps"]) == checklist.steps.count()
    assert all(step["source_url"] for step in section["steps"])
