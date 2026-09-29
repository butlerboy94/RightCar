# The real assistant client: Claude through the Anthropic API (CLAUDE.md
# section 4, AI_ADAPTER=anthropic). Only client.get_client() imports
# this, so business logic never touches the provider directly (D10).
#
# How a question is sent:
# - system: the versioned prompt, then the deal context as JSON. The JSON
#   is serialized with sorted keys so the same deal produces the same
#   bytes, which lets prompt caching reuse it across follow-up questions.
# - messages: the recent turns the browser sent back, then the question.
# - output_config.format: a JSON schema, so the reply is always
#   {answer, knows_answer, cited_sections} and never free text.
# - fallbacks "default": if Claude's safety filter declines a question,
#   Anthropic re-runs it on its recommended fallback model instead of
#   failing. A refusal that survives that becomes a polite "can't help".
#
# Every failure (network, rate limit, bad key, an unreadable reply)
# becomes AssistantUnavailable, which the API turns into a friendly 503.
# The request id is logged so a failure can be traced with Anthropic.
import json
import logging
from typing import Any, cast

import anthropic
from anthropic.types import MessageParam, OutputConfigParam, TextBlockParam
from django.conf import settings

from .client import AssistantClient, AssistantReply, AssistantUnavailable, Turn

logger = logging.getLogger(__name__)

# The beta header that enables the fallbacks parameter's "default" form.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# Plenty for a few sentences plus the model's thinking. Non-streaming
# requests stay well under the SDK's timeout at this size.
MAX_TOKENS = 8000

REPLY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "knows_answer": {"type": "boolean"},
        "cited_sections": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["answer", "knows_answer", "cited_sections"],
    "additionalProperties": False,
}

UNAVAILABLE = "The assistant isn't available right now. Please try again in a minute."
REFUSED = (
    "Sorry, I can't help with that one. I can answer questions about how RightCar works and about your deal."
)


def _messages(history: list[Turn], question: str) -> list[MessageParam]:
    """The conversation in the shape the API expects: it starts with the
    person, and the roles alternate. The browser's history is trusted
    for neither, so a leading assistant turn is dropped and back-to-back
    turns from the same side are joined."""
    merged: list[Turn] = []
    for turn in [*history, Turn(role="user", text=question)]:
        if not merged and turn.role == "assistant":
            continue
        if merged and merged[-1].role == turn.role:
            merged[-1] = Turn(role=turn.role, text=merged[-1].text + "\n\n" + turn.text)
        else:
            merged.append(turn)
    return [{"role": turn.role, "content": turn.text} for turn in merged]


class AnthropicAssistantClient(AssistantClient):
    simulated = False

    def __init__(self) -> None:
        if not settings.ANTHROPIC_API_KEY:
            raise AssistantUnavailable(UNAVAILABLE)
        # A short timeout: someone is waiting on a phone. The SDK retries
        # connection errors, 429s, and 5xx twice with backoff by itself.
        self._client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=60.0, max_retries=2)

    def reply(self, *, system: str, context: dict[str, Any], question: str, history: list[Turn]) -> AssistantReply:
        context_json = json.dumps(context, sort_keys=True, ensure_ascii=False)
        system_blocks: list[TextBlockParam] = [
            {"type": "text", "text": system},
            {
                "type": "text",
                "text": f"Context (JSON, produced by RightCar):\n{context_json}",
                # A cache breakpoint after the context: every question on
                # the same deal reuses the prompt and context, even when
                # the browser's history window has moved on.
                "cache_control": {"type": "ephemeral"},
            },
        ]
        output_config: OutputConfigParam = {
            # A settings string, checked by the API (a bad value is a 400).
            "effort": cast(Any, settings.AI_EFFORT),
            "format": {"type": "json_schema", "schema": REPLY_SCHEMA},
        }
        try:
            response = self._client.messages.create(
                model=settings.AI_MODEL,
                max_tokens=MAX_TOKENS,
                system=system_blocks,
                messages=_messages(history, question),
                # Also caches the conversation so far, so the next
                # follow-up in the same chat re-reads it from the cache.
                cache_control={"type": "ephemeral"},
                output_config=output_config,
                extra_headers={"anthropic-beta": FALLBACK_BETA},
                extra_body={"fallbacks": "default"},
            )
        except anthropic.AuthenticationError as exc:
            logger.error("Anthropic rejected the API key, check ANTHROPIC_API_KEY", extra={"error": str(exc)})
            raise AssistantUnavailable(UNAVAILABLE) from exc
        except anthropic.RateLimitError as exc:
            logger.warning("Anthropic rate limit hit", extra={"error": str(exc)})
            raise AssistantUnavailable(UNAVAILABLE) from exc
        except anthropic.APIStatusError as exc:
            logger.error(
                "Anthropic API error",
                extra={"status": exc.status_code, "request_id": exc.request_id, "error": str(exc)},
            )
            raise AssistantUnavailable(UNAVAILABLE) from exc
        except anthropic.APIConnectionError as exc:
            logger.warning("Couldn't reach the Anthropic API", extra={"error": str(exc)})
            raise AssistantUnavailable(UNAVAILABLE) from exc

        logger.info(
            "Assistant reply",
            extra={
                "request_id": response._request_id,
                "model": response.model,
                "stop_reason": response.stop_reason,
                "input_tokens": response.usage.input_tokens,
                "cache_read_tokens": response.usage.cache_read_input_tokens,
                "cache_write_tokens": response.usage.cache_creation_input_tokens,
                "output_tokens": response.usage.output_tokens,
            },
        )
        return parse_response(response)


def parse_response(response: Any) -> AssistantReply:
    """Turns the API response into an AssistantReply. Checks the stop
    reason before reading anything: a refusal carries no answer, and a
    reply cut off by max_tokens is unreadable JSON."""
    if response.stop_reason == "refusal":
        return AssistantReply(answer=REFUSED, knows_answer=False)
    if response.stop_reason != "end_turn":
        logger.warning("Assistant reply stopped early", extra={"stop_reason": response.stop_reason})
        raise AssistantUnavailable(UNAVAILABLE)
    text = next((block.text for block in response.content if block.type == "text"), None)
    try:
        data = json.loads(text or "")
        return AssistantReply(
            answer=str(data["answer"]),
            knows_answer=bool(data["knows_answer"]),
            cited_sections=[str(section) for section in data["cited_sections"]],
        )
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        logger.error("Assistant reply wasn't the expected JSON", extra={"request_id": getattr(response, "_request_id", None)})
        raise AssistantUnavailable(UNAVAILABLE) from exc
