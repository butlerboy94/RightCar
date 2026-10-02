# apps.assistant.anthropic_client without the network: the request it
# builds, how it reads each kind of response, and that every failure
# becomes a friendly AssistantUnavailable. The live check against the
# real API is manual (docs/BUILD_LOG.md), it costs money.
import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from apps.assistant import anthropic_client as ac
from apps.assistant.client import AssistantUnavailable, Turn, get_client

CONTEXT = {"deal": {"state": "funded", "b": 1, "a": 2}}


def fake_response(text=None, stop_reason="end_turn"):
    content = [SimpleNamespace(type="text", text=text)] if text is not None else []
    usage = SimpleNamespace(input_tokens=10, cache_read_input_tokens=0, cache_creation_input_tokens=0, output_tokens=5)
    return SimpleNamespace(
        content=content, stop_reason=stop_reason, usage=usage, model="claude-sonnet-5-5", _request_id="req_test"
    )


@pytest.fixture
def real_client(settings, monkeypatch):
    """The real client with its HTTP call replaced, recording what it sent."""
    settings.ANTHROPIC_API_KEY = "sk-ant-test-not-a-real-key"
    settings.AI_MODEL = "claude-sonnet-5-5"
    settings.AI_EFFORT = "medium"
    client = ac.AnthropicAssistantClient()
    sent = {}

    def create(**kwargs):
        sent.update(kwargs)
        return create.response

    create.response = fake_response(json.dumps({"answer": "Hi.", "knows_answer": True, "cited_sections": ["deal"]}))
    monkeypatch.setattr(client._client.messages, "create", create)
    client.sent = sent
    client.create = create
    return client


def test_factory_picks_the_real_client(settings):
    settings.AI_ADAPTER = "anthropic"
    settings.ANTHROPIC_API_KEY = "sk-ant-test-not-a-real-key"
    assert isinstance(get_client(), ac.AnthropicAssistantClient)


def test_no_api_key_means_unavailable_not_a_crash(settings):
    settings.ANTHROPIC_API_KEY = ""
    with pytest.raises(AssistantUnavailable):
        ac.AnthropicAssistantClient()


def test_request_shape(real_client):
    reply = real_client.reply(system="PROMPT", context=CONTEXT, question="What next?", history=[])
    assert reply.answer == "Hi." and reply.cited_sections == ["deal"]
    sent = real_client.sent
    assert sent["model"] == "claude-sonnet-5-5"
    assert sent["system"][0]["text"] == "PROMPT"
    # Sorted keys: the same deal always produces the same bytes (caching).
    assert json.dumps(CONTEXT, sort_keys=True) in sent["system"][1]["text"]
    assert sent["messages"] == [{"role": "user", "content": "What next?"}]
    assert sent["output_config"]["effort"] == "medium"
    assert sent["output_config"]["format"]["schema"] == ac.REPLY_SCHEMA
    assert sent["cache_control"] == {"type": "ephemeral"}
    # A breakpoint right after the context, so every question on the deal
    # reuses it however the history window moves.
    assert sent["system"][1]["cache_control"] == {"type": "ephemeral"}
    assert sent["extra_body"] == {"fallbacks": "default"}
    assert sent["extra_headers"] == {"anthropic-beta": ac.FALLBACK_BETA}


def test_history_is_made_valid_for_the_api():
    history = [
        Turn(role="assistant", text="Hello! Ask me anything."),  # dropped, the API starts with the person
        Turn(role="user", text="Hi"),
        Turn(role="user", text="Are you there?"),  # joined with the one before
        Turn(role="assistant", text="Yes."),
    ]
    assert ac._messages(history, "What's my fee?") == [
        {"role": "user", "content": "Hi\n\nAre you there?"},
        {"role": "assistant", "content": "Yes."},
        {"role": "user", "content": "What's my fee?"},
    ]


def test_refusal_becomes_a_polite_cant_help(real_client):
    real_client.create.response = fake_response(stop_reason="refusal")
    reply = real_client.reply(system="P", context=CONTEXT, question="?", history=[])
    assert reply.answer == ac.REFUSED and reply.knows_answer is False


@pytest.mark.parametrize(
    "response",
    [
        fake_response('{"answer": "cut off', stop_reason="max_tokens"),
        fake_response("not json"),
        fake_response(json.dumps({"answer": "missing fields"})),
        fake_response(None),
    ],
)
def test_unreadable_replies_are_unavailable(real_client, response):
    real_client.create.response = response
    with pytest.raises(AssistantUnavailable):
        real_client.reply(system="P", context=CONTEXT, question="?", history=[])


def _raise(exc):
    def create(**kwargs):
        raise exc

    return create


REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


@pytest.mark.parametrize(
    "exc",
    [
        anthropic.APIConnectionError(request=REQUEST),
        anthropic.AuthenticationError("bad key", response=httpx2.Response(401, request=REQUEST), body=None),
        anthropic.RateLimitError("slow down", response=httpx2.Response(429, request=REQUEST), body=None),
        anthropic.InternalServerError("oops", response=httpx2.Response(500, request=REQUEST), body=None),
    ],
)
def test_api_failures_are_unavailable(real_client, monkeypatch, exc):
    monkeypatch.setattr(real_client._client.messages, "create", _raise(exc))
    with pytest.raises(AssistantUnavailable):
        real_client.reply(system="P", context=CONTEXT, question="?", history=[])


@pytest.mark.django_db
def test_endpoint_returns_503_when_the_model_is_down(settings, monkeypatch):
    from rest_framework.test import APIClient

    from apps.deals.tests.factories import UserFactory

    settings.AI_ADAPTER = "anthropic"
    settings.ANTHROPIC_API_KEY = ""
    client = APIClient()
    client.force_login(UserFactory())
    response = client.post("/api/assistant/", {"question": "hi"}, format="json")
    assert response.status_code == 503
    assert response.json()["code"] == "assistant_unavailable"
