# The assistant's language model client, behind one interface (CLAUDE.md
# D10): a mock for development, tests, and the demo, and the Anthropic API
# for real answers (anthropic_client.py). settings.AI_ADAPTER picks one,
# and services.py only ever calls get_client().
#
# Every client returns the same structured reply: the answer, whether the
# context actually contained it, and which context sections it used.
# guardrails.py checks that reply before anyone sees it.
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


@dataclass(frozen=True)
class Turn:
    """One earlier message in the conversation, sent back by the browser.
    Conversations aren't stored on the server."""

    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class AssistantReply:
    answer: str
    knows_answer: bool
    cited_sections: list[str] = field(default_factory=list)


class AssistantUnavailable(Exception):
    """The model couldn't be reached or didn't give a usable answer. The
    message is safe to show the person."""


class AssistantClient(ABC):
    # True for anything simulated, so the UI can say so (CLAUDE.md
    # section 17 rule 14).
    simulated = False

    @abstractmethod
    def reply(self, *, system: str, context: dict[str, Any], question: str, history: list[Turn]) -> AssistantReply:
        """Answers one question from the given context."""


class MockAssistantClient(AssistantClient):
    """A rule-based stand-in that answers a few common questions straight
    from the context, so the whole flow works with no API key. Tests can
    queue exact replies (including bad ones, to prove the guardrails catch
    them) with MockAssistantClient.script()."""

    simulated = True
    _scripted: list[AssistantReply] = []

    @classmethod
    def script(cls, *replies: AssistantReply) -> None:
        """Tests only: the next replies to return, in order."""
        cls._scripted.extend(replies)

    @classmethod
    def reset(cls) -> None:
        cls._scripted.clear()

    def reply(self, *, system: str, context: dict[str, Any], question: str, history: list[Turn]) -> AssistantReply:
        if self._scripted:
            return self._scripted.pop(0)
        q = question.lower()
        deal = context.get("deal")
        # Maryland questions first: "MVA fees" is about the checklist, not
        # RightCar's own fee.
        if any(word in q for word in ("tax", "title", "regist", "mva", "tag", "plate")) and "titling_checklist" in context:
            return _checklist_reply(context["titling_checklist"])
        if "fee" in q or "cost" in q or "pay" in q:
            return _fee_reply(context)
        if any(word in q for word in ("document", "bill of sale", "odometer", "sign")) and context.get("documents"):
            lines = [f"{doc['title']}: {doc['meaning']}" for doc in context["documents"]]
            return AssistantReply(answer="\n".join(lines), knows_answer=True, cited_sections=["documents"])
        if deal is not None:
            next_steps = [item["meaning"] for item in deal["what_you_can_do_now"] if item["action"] not in ("cancel", "dispute")]
            answer = deal["state_meaning"]
            if next_steps:
                answer += " What you can do now: " + " ".join(next_steps)
            return AssistantReply(answer=answer, knows_answer=True, cited_sections=["deal"])
        return AssistantReply(
            answer=(
                "I can answer questions about how RightCar works and about your deals. I don't know the answer "
                "to that one, so please contact RightCar support."
            ),
            knows_answer=False,
        )


def _fee_reply(context: dict[str, Any]) -> AssistantReply:
    fees = context.get("fees")
    if fees is None:
        standard = context["how_rightcar_works"]["standard_fees"]
        return AssistantReply(
            answer=(
                f"RightCar charges the buyer {standard['buyer_fee']['display']} and the seller "
                f"{standard['seller_fee']['display']}, only when a deal completes."
            ),
            knows_answer=True,
            cited_sections=["how_rightcar_works"],
        )
    mine = fees["buyer_fee"] if context["deal"]["your_role"] == "buyer" else fees["seller_fee"]
    answer = f"Your RightCar fee is {mine['display']}. {fees['when_charged']}"
    if not fees["will_be_charged"]:
        answer = "This deal didn't complete, so no RightCar fee is charged."
    return AssistantReply(answer=answer, knows_answer=True, cited_sections=["fees"])


def _checklist_reply(checklist: dict[str, Any]) -> AssistantReply:
    if not checklist["started"]:
        return AssistantReply(answer=checklist["meaning"], knows_answer=True, cited_sections=["titling_checklist"])
    estimate = checklist["fee_estimate"]
    low, high = estimate["total_low"]["display"], estimate["total_high"]["display"]
    total = low if low == high else f"between {low} and {high}"
    return AssistantReply(
        answer=f"Your estimated Maryland titling and registration fees come to {total}. {checklist['estimates_only']}",
        knows_answer=True,
        cited_sections=["titling_checklist"],
    )


def get_client() -> AssistantClient:
    """The client settings.AI_ADAPTER selects (CLAUDE.md section 5.7)."""
    if settings.AI_ADAPTER == "mock":
        return MockAssistantClient()
    if settings.AI_ADAPTER == "anthropic":
        # Imported here so the mock (dev, tests, the demo) never needs the
        # SDK loaded.
        from .anthropic_client import AnthropicAssistantClient

        return AnthropicAssistantClient()
    raise ImproperlyConfigured(f"Unknown AI_ADAPTER {settings.AI_ADAPTER!r}.")
