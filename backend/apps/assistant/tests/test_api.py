# /api/assistant/ end to end with the mock client: who can ask about
# which deal, that answers come from the context, and that a bad model
# reply never reaches the person.
import logging

import pytest
from rest_framework.test import APIClient

from apps.assistant.client import AssistantReply, MockAssistantClient
from apps.assistant.guardrails import BLOCKED_ANSWER
from apps.assistant.prompts import CURRENT, system_prompt
from apps.core.money import format_cents
from apps.deals.models import DealRole
from apps.deals.tests.builders import build_deal_at
from apps.deals.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

URL = "/api/assistant/"


def client_for(user):
    client = APIClient()
    client.force_login(user)
    return client


def ask(client, question, deal=None, history=None):
    body = {"question": question, "history": history or []}
    if deal is not None:
        body["deal_id"] = str(deal.id)
    return client.post(URL, body, format="json")


def test_needs_sign_in():
    assert APIClient().post(URL, {"question": "hi"}, format="json").status_code == 403


def test_general_question_without_a_deal(settings):
    response = ask(client_for(UserFactory()), "What are the fees?")
    assert response.status_code == 200
    body = response.json()
    assert format_cents(settings.BUYER_FEE_CENTS) in body["answer"]
    assert body["cited_sections"] == ["how_rightcar_works"]
    assert body["simulated"] is True
    assert body["prompt_version"] == CURRENT


def test_answers_about_the_callers_own_deal():
    deal, terms = build_deal_at("terms_agreed")
    seller = deal.parties.get(role=DealRole.SELLER).user
    body = ask(client_for(seller), "How much is my fee?", deal).json()
    assert format_cents(terms.seller_fee_cents) in body["answer"]
    assert body["knows_answer"] is True and body["blocked"] is False


def test_someone_elses_deal_is_a_404():
    deal, _ = build_deal_at("terms_agreed")
    assert ask(client_for(UserFactory()), "What's the price?", deal).status_code == 404


def test_invented_amount_never_reaches_the_person(caplog):
    deal, _ = build_deal_at("closed")
    buyer = deal.parties.get(role=DealRole.BUYER).user
    MockAssistantClient.script(
        AssistantReply(answer="Your MVA fees will be $412.37.", knows_answer=True, cited_sections=["deal"])
    )
    with caplog.at_level(logging.WARNING, logger="apps.assistant.services"):
        body = ask(client_for(buyer), "How much will the MVA charge?", deal).json()
    assert body["answer"] == BLOCKED_ANSWER
    assert body["blocked"] is True and body["knows_answer"] is False
    assert "$412.37" not in str(body)
    # Logged for review, with the reason but never the question.
    record = next(r for r in caplog.records if r.message == "Assistant reply blocked")
    assert record.problems == ["amount not in context: 41237 cents"]
    assert "MVA" not in record.getMessage()


def test_guarantee_never_reaches_the_person():
    deal, _ = build_deal_at("vehicle_verified")
    buyer = deal.parties.get(role=DealRole.BUYER).user
    MockAssistantClient.script(
        AssistantReply(answer="The title is guaranteed clean.", knows_answer=True, cited_sections=["title_check"])
    )
    assert ask(client_for(buyer), "Is the title ok?", deal).json()["blocked"] is True


def test_history_is_capped():
    history = [{"role": "user", "text": "hi"}] * 11
    assert ask(client_for(UserFactory()), "hi", history=history).status_code == 400


def test_question_length_is_capped():
    assert ask(client_for(UserFactory()), "x" * 1001).status_code == 400


def test_prompt_carries_the_section_9_rules():
    prompt = system_prompt()
    for rule in ("Answer only from the context", "Never state a law", "guarantee", "legal", "zip code", "em dashes"):
        assert rule in prompt
