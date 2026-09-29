# Answering one question (CLAUDE.md section 9, "How it works"): build the
# context from our own data, ask the model with the current prompt, check
# the reply with the guardrails, and return either the answer or a safe
# "I couldn't answer that" message.
#
# Nothing here changes a deal, and nothing is stored: the question and
# answer live only in the person's browser. A blocked answer is logged
# (why it was blocked, never the question text) so the prompt and
# guardrails can be improved.
import logging
from dataclasses import dataclass, field

from apps.deals.models import Deal, DealParty

from . import guardrails, prompts
from .client import AssistantReply, Turn, get_client
from .context import build_context

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AssistantAnswer:
    answer: str
    knows_answer: bool
    cited_sections: list[str] = field(default_factory=list)
    # True when the guardrails replaced the model's reply.
    blocked: bool = False
    # True when the mock client answered (CLAUDE.md section 17 rule 14).
    simulated: bool = False
    prompt_version: str = prompts.CURRENT


def ask(*, question: str, history: list[Turn], deal: Deal | None = None, party: DealParty | None = None) -> AssistantAnswer:
    """Answers question for the person whose party this is (or, with no
    deal, about RightCar in general). The caller has already checked
    that party belongs to the signed-in user. Raises
    client.AssistantUnavailable when the model can't be reached."""
    context = build_context(deal=deal, party=party)
    client = get_client()
    reply: AssistantReply = client.reply(
        system=prompts.system_prompt(), context=context, question=question, history=history
    )
    result = guardrails.check(reply, context)
    if not result.passed:
        logger.warning(
            "Assistant reply blocked",
            extra={"deal_id": str(deal.pk) if deal else None, "problems": result.problems, "prompt": prompts.CURRENT},
        )
        return AssistantAnswer(
            answer=guardrails.BLOCKED_ANSWER, knows_answer=False, blocked=True, simulated=client.simulated
        )
    return AssistantAnswer(
        answer=guardrails.tidy(reply.answer),
        knows_answer=reply.knows_answer,
        cited_sections=reply.cited_sections,
        simulated=client.simulated,
    )
