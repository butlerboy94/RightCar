# Checks every assistant reply before it is shown (CLAUDE.md section 9,
# step 3). The prompt asks the model to follow the rules, and this file
# checks the ones that can be checked mechanically, so a model that
# ignores its instructions still can't show someone an invented number.
#
# A reply is blocked when it:
# - mentions a dollar amount that isn't in the context (a formatted amount,
#   or an amount inside our own explanation text, never inside text a
#   person typed, see context.USER_WRITTEN_KEYS),
# - mentions a percentage that isn't in our own context text,
# - uses "guarantee" in any form (D13),
# - states a fact without citing a context section, or cites a section
#   that doesn't exist or is empty.
#
# What this can't check: whether a sentence with no number in it is
# true, or whether advice slipped in. Those rest on the prompt, which is
# why answers cite their sections and people can report a bad answer.
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from .client import AssistantReply
from .context import USER_WRITTEN_KEYS

# "$1,234.56", "$ 99", "$25000"
_DOLLAR_SIGN = re.compile(r"\$\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?")
# "99 dollars", "1,500.00 USD"
_DOLLAR_WORD = re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?\s*(?:dollars?|usd|bucks)\b", re.IGNORECASE)
# "6.5%", "6.5 percent"
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent\b)", re.IGNORECASE)
_GUARANTEE = re.compile(r"guarant", re.IGNORECASE)

# What a person sees instead of a blocked answer.
BLOCKED_ANSWER = (
    "Sorry, I couldn't give you a reliable answer to that. Please check the details on your deal screen, or "
    "contact RightCar support."
)


@dataclass
class GuardrailResult:
    problems: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.problems


def amounts_in(text: str) -> set[int]:
    """Every dollar amount written in text, in cents."""
    found = set()
    for pattern in (_DOLLAR_SIGN, _DOLLAR_WORD):
        for whole, fraction in pattern.findall(text):
            found.add(int(whole.replace(",", "")) * 100 + int((fraction or "0").ljust(2, "0")))
    return found


def percents_in(text: str) -> set[Decimal]:
    found = set()
    for number in _PERCENT.findall(text):
        try:
            found.add(Decimal(number).normalize())
        except InvalidOperation:
            continue
    return found


def _trusted_strings_and_amounts(value: Any, strings: list[str], amounts: set[int]) -> None:
    """Walks the context collecting every formatted amount and every
    string our own code wrote. Skips anything a person typed."""
    if isinstance(value, dict):
        if isinstance(value.get("cents"), int) and "display" in value:
            amounts.add(value["cents"])
        for key, child in value.items():
            if key in USER_WRITTEN_KEYS:
                continue
            _trusted_strings_and_amounts(child, strings, amounts)
    elif isinstance(value, list):
        for child in value:
            _trusted_strings_and_amounts(child, strings, amounts)
    elif isinstance(value, str):
        strings.append(value)


def allowed_amounts_and_percents(context: dict[str, Any]) -> tuple[set[int], set[Decimal]]:
    """The only amounts (cents) and percentages an answer may mention."""
    strings: list[str] = []
    amounts: set[int] = set()
    _trusted_strings_and_amounts(context, strings, amounts)
    percents: set[Decimal] = set()
    for text in strings:
        amounts |= amounts_in(text)
        percents |= percents_in(text)
    return amounts, percents


def check(reply: AssistantReply, context: dict[str, Any]) -> GuardrailResult:
    result = GuardrailResult()
    allowed_amounts, allowed_percents = allowed_amounts_and_percents(context)

    for cents in sorted(amounts_in(reply.answer) - allowed_amounts):
        result.problems.append(f"amount not in context: {cents} cents")
    for percent in sorted(percents_in(reply.answer) - allowed_percents):
        result.problems.append(f"percentage not in context: {percent}%")
    if _GUARANTEE.search(reply.answer):
        result.problems.append("uses the word guarantee")

    if reply.knows_answer and not reply.cited_sections:
        result.problems.append("states facts without citing a context section")
    for section in reply.cited_sections:
        # "terms" or "terms.price": the top-level section must exist and
        # hold something.
        top = section.split(".", 1)[0]
        if context.get(top) in (None, [], {}):
            result.problems.append(f"cites a missing section: {section}")
    if not reply.answer.strip():
        result.problems.append("empty answer")
    return result


def tidy(answer: str) -> str:
    """House style for UI copy, even if the model slips: no em dashes
    (CLAUDE.md section 17 rule 3), and plain text, since the app shows
    answers as text, so markdown bold and headings would show up as
    stray asterisks and hashes."""
    answer = re.sub(r"\s*\u2014\s*", ", ", answer)
    answer = re.sub(r"\*\*(.+?)\*\*", r"\1", answer)
    answer = re.sub(r"^#{1,6}\s+", "", answer, flags=re.MULTILINE)
    return answer.strip()
