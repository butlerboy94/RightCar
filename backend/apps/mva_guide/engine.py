# Evaluates the rules for one buyer (CLAUDE.md section 10): which rules
# are in effect on the relevant date, which requirements apply to this
# buyer's answers and vehicle, and what the fees add up to.
#
# Nothing here knows any Maryland fact. Every amount, rate, and condition
# comes from FeeRule and Requirement rows (loaded from
# fixtures/maryland_v1.json, editable in admin), so a law change is a
# data change, never a code change (CLAUDE.md section 17 rule 9).
#
# Requirement.conditions is a small JSON rule language, evaluated here
# without eval() or any code execution:
#
#   {}                                          always applies
#   {"all": [cond, ...]}                        every condition is true
#   {"any": [cond, ...]}                        at least one is true
#   {"not": cond}                               cond is false
#   {"answer": "county", "in": ["montgomery"]}  an interview answer is one of these
#   {"answer": "county", "not_in": [...]}       ...is none of these
#   {"answer": "has_md_insurance", "equals": "no"}
#   {"model_year_at_least": 2011}               vehicle facts, see Facts
#   {"model_year_at_most": 1995}
#   {"vehicle_age_at_least": 7}                 sale year minus model year
#
# An unknown key raises RuleError instead of quietly evaluating to False,
# so a typo in admin fails loudly (validate_condition runs on save).
#
# When a fact is unknown (the VIN never decoded a model year), a
# comparison on it is False. Conditions are written so that unknown means
# the step is SHOWN: "odometer disclosure needed" is written as
# {"not": {"model_year_at_most": 2010}}, never as
# {"model_year_at_least": 2011}, so a buyer with an undecoded VIN still
# sees the step rather than silently missing one.
import datetime
from dataclasses import asdict, dataclass, field, replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import Q, QuerySet

from .models import EffectiveDateBasis, FeeKind, FeeRule, Requirement, RuleSet


class RuleError(Exception):
    """A rule is malformed, or a rule the engine needs has no row in
    effect on the relevant date. Either way, a person has to fix the
    rules, the engine never guesses a value."""


@dataclass(frozen=True)
class Facts:
    """Everything the rules are evaluated against for one buyer."""

    sale_date: datetime.date
    # The date the buyer titles the car. Defaults to today when a
    # checklist is generated.
    titling_date: datetime.date
    price_cents: int
    model_year: int | None
    answers: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["sale_date"] = self.sale_date.isoformat()
        data["titling_date"] = self.titling_date.isoformat()
        return data


# --- Rule selection ---


def active_ruleset(state: str) -> RuleSet:
    ruleset = RuleSet.objects.filter(state=state, is_active=True).first()
    if ruleset is None:
        raise RuleError(f"No active rule set for {state}. Load one with `make seed`.")
    return ruleset


def in_effect(queryset: QuerySet, on: datetime.date) -> QuerySet:
    """Rows whose effective range includes `on` (effective_to inclusive)."""
    return queryset.filter(effective_from__lte=on).filter(
        Q(effective_to__isnull=True) | Q(effective_to__gte=on)
    )


def _basis_date(rule, facts: Facts) -> datetime.date:
    if rule.effective_date_basis == EffectiveDateBasis.SALE_DATE:
        return facts.sale_date
    return facts.titling_date


def _is_in_effect(rule, facts: Facts) -> bool:
    """Same test as in_effect(), for one already-loaded row, judged on
    whichever date that rule's effective_date_basis names."""
    on = _basis_date(rule, facts)
    return rule.effective_from <= on and (rule.effective_to is None or rule.effective_to >= on)


def fee_rule(ruleset: RuleSet, code: str, facts: Facts) -> FeeRule:
    """The one FeeRule row for `code` in effect on the date that rule is
    judged by. Raises RuleError if there is none, or if two overlap."""
    candidates = [
        rule for rule in FeeRule.objects.filter(ruleset=ruleset, code=code) if _is_in_effect(rule, facts)
    ]
    if not candidates:
        raise RuleError(f"No '{code}' fee rule in effect for these dates in {ruleset.code}.")
    if len(candidates) > 1:
        raise RuleError(f"More than one '{code}' fee rule in effect at once in {ruleset.code}.")
    return candidates[0]


def applicable_requirements(ruleset: RuleSet, facts: Facts) -> list[Requirement]:
    """Requirements in effect on their basis date whose conditions are
    true for this buyer, in checklist order."""
    return [
        requirement
        for requirement in Requirement.objects.filter(ruleset=ruleset).order_by("order")
        if _is_in_effect(requirement, facts) and evaluate_condition(requirement.conditions, facts)
    ]


# --- Conditions ---

_COMBINATORS = {"all", "any", "not"}
_FACT_COMPARISONS = {"model_year_at_least", "model_year_at_most", "vehicle_age_at_least"}
_ANSWER_OPERATORS = {"in", "not_in", "equals"}


def validate_condition(condition: Any) -> None:
    """Raises RuleError if `condition` isn't well-formed. Called when a
    Requirement is saved through admin, and by the fixture tests."""
    if not isinstance(condition, dict):
        raise RuleError(f"A condition must be a JSON object, got {condition!r}.")
    if not condition:
        return
    keys = set(condition)
    if keys & _COMBINATORS:
        if len(keys) != 1:
            raise RuleError(f"'all', 'any', and 'not' must stand alone: {condition!r}")
        (key,) = keys
        if key == "not":
            validate_condition(condition["not"])
        else:
            parts = condition[key]
            if not isinstance(parts, list) or not parts:
                raise RuleError(f"'{key}' needs a non-empty list: {condition!r}")
            for part in parts:
                validate_condition(part)
        return
    if "answer" in keys:
        operators = keys - {"answer"}
        if len(operators) != 1 or not operators <= _ANSWER_OPERATORS:
            raise RuleError(f"An answer condition needs exactly one of {sorted(_ANSWER_OPERATORS)}: {condition!r}")
        # Local import: interview.py imports this module.
        from .interview import QUESTIONS_BY_KEY

        question = QUESTIONS_BY_KEY.get(condition["answer"])
        if question is None:
            raise RuleError(f"Unknown interview question {condition['answer']!r}.")
        (operator,) = operators
        values = condition[operator] if operator != "equals" else [condition[operator]]
        if not isinstance(values, list):
            raise RuleError(f"'{operator}' needs a list: {condition!r}")
        unknown = set(values) - question.option_values
        if unknown:
            raise RuleError(f"{sorted(unknown)} are not options for question {question.key!r}.")
        return
    if len(keys) == 1 and keys <= _FACT_COMPARISONS:
        (key,) = keys
        if not isinstance(condition[key], int):
            raise RuleError(f"'{key}' needs a whole number: {condition!r}")
        return
    raise RuleError(f"Unknown condition: {condition!r}")


def evaluate_condition(condition: dict, facts: Facts) -> bool:
    validate_condition(condition)
    return _evaluate(condition, facts)


def _evaluate(condition: dict, facts: Facts) -> bool:
    if not condition:
        return True
    if "all" in condition:
        return all(_evaluate(part, facts) for part in condition["all"])
    if "any" in condition:
        return any(_evaluate(part, facts) for part in condition["any"])
    if "not" in condition:
        return not _evaluate(condition["not"], facts)
    if "answer" in condition:
        answer = facts.answers.get(condition["answer"])
        if "equals" in condition:
            return answer == condition["equals"]
        if "in" in condition:
            return answer in condition["in"]
        return answer not in condition["not_in"]
    # Fact comparisons. Unknown model year: False (see the module comment).
    if facts.model_year is None:
        return False
    if "model_year_at_least" in condition:
        return facts.model_year >= condition["model_year_at_least"]
    if "model_year_at_most" in condition:
        return facts.model_year <= condition["model_year_at_most"]
    # vehicle_age_at_least
    # TODO(verify): Maryland's statute says "a designated model year that
    # is seven years old or older". This reads it as (year of sale minus
    # model year) >= 7, confirm that is how the MVA counts.
    return facts.sale_date.year - facts.model_year >= condition["vehicle_age_at_least"]


# --- Fees ---


@dataclass(frozen=True)
class FeeLine:
    """One estimated fee, with everything needed to explain it. low and
    high differ only when the answer that decides the amount was "not
    sure"."""

    code: str
    name: str
    low_cents: int
    high_cents: int
    included_in_total: bool
    explanation: str
    source_url: str
    source_title: str
    rule_effective_from: str

    @property
    def is_range(self) -> bool:
        return self.low_cents != self.high_cents


def percent_of(basis_cents: int, rate_basis_points: int) -> int:
    """basis x rate, rounded half up to the cent. Integer and Decimal
    math only, never float (CLAUDE.md section 7 rule 1).
    TODO(verify): whether the MVA rounds the excise tax to the cent or to
    the dollar."""
    exact = Decimal(basis_cents) * Decimal(rate_basis_points) / Decimal(10_000)
    return int(exact.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _flat(rule: FeeRule) -> int:
    if rule.kind != FeeKind.FLAT or rule.amount_cents is None:
        raise RuleError(f"'{rule.code}' must be a flat fee with an amount.")
    return rule.amount_cents


def _line(rule: FeeRule, low: int, high: int | None = None, *, explanation: str = "", included: bool = True) -> FeeLine:
    return FeeLine(
        code=rule.code,
        name=rule.name,
        low_cents=low,
        high_cents=low if high is None else high,
        included_in_total=included,
        explanation=explanation or rule.explanation,
        source_url=rule.source_url,
        source_title=rule.source_title,
        rule_effective_from=rule.effective_from.isoformat(),
    )


# Interview answer -> registration FeeRule code. "not_sure" becomes a
# range across all three.
_REGISTRATION_BY_WEIGHT = {
    "3500_or_less": "registration_class_a_3500_or_less",
    "3501_to_3700": "registration_class_a_3501_to_3700",
    "over_3700": "registration_class_a_over_3700",
}


def estimate_fees(ruleset: RuleSet, facts: Facts) -> list[FeeLine]:
    """Every fee this buyer should expect at the MVA, each traced to its
    rule and source. Estimates only: the MVA calculates the real amounts
    when the buyer titles the car."""
    answers = facts.answers
    lines: list[FeeLine] = []

    title = fee_rule(ruleset, "title_fee", facts)
    lines.append(_line(title, _flat(title)))

    excise = fee_rule(ruleset, "excise_tax", facts)
    assert excise.rate_basis_points is not None, "enforced by mva_guide_feerule_amount_matches_kind"
    if answers.get("active_duty_military") == "yes":
        lines.append(
            _line(
                excise,
                0,
                explanation=(
                    "Active-duty service members titling in their own name are exempt from the "
                    "excise tax. Bring proof of active-duty status (DD-214 or official orders in "
                    "your name)."
                ),
            )
        )
    else:
        basis = max(facts.price_cents, excise.minimum_basis_cents or 0)
        lines.append(_line(excise, percent_of(basis, excise.rate_basis_points)))

    if answers.get("plates") == "transfer":
        transfer = fee_rule(ruleset, "tag_transfer", facts)
        lines.append(_line(transfer, _flat(transfer)))
    else:
        weight = answers.get("vehicle_weight", "not_sure")
        codes = [_REGISTRATION_BY_WEIGHT[weight]] if weight in _REGISTRATION_BY_WEIGHT else list(
            _REGISTRATION_BY_WEIGHT.values()
        )
        rules = [fee_rule(ruleset, code, facts) for code in codes]
        amounts = [_flat(rule) for rule in rules]
        if len(rules) == 1:
            lines.append(_line(rules[0], amounts[0]))
        else:
            ranged = _line(
                rules[0],
                min(amounts),
                max(amounts),
                explanation=(
                    "Registration depends on the car's shipping weight, which the MVA uses to "
                    "set the fee. Until you know it, this shows the range for a passenger car."
                ),
            )
            lines.append(replace(ranged, code="registration_class_a", name="Registration (passenger car)"))

    if answers.get("already_inspected") != "yes":
        temporary = fee_rule(ruleset, "temporary_registration", facts)
        lines.append(_line(temporary, _flat(temporary), included=False))

    return lines


def total_cents(lines: list[FeeLine]) -> tuple[int, int]:
    """(low, high) total of the lines included in the total."""
    included = [line for line in lines if line.included_in_total]
    return sum(line.low_cents for line in included), sum(line.high_cents for line in included)


def fee_estimate_snapshot(lines: list[FeeLine]) -> dict[str, Any]:
    """JSON-safe form stored on BuyerChecklist.fee_estimate."""
    low, high = total_cents(lines)
    return {
        "lines": [asdict(line) for line in lines],
        "total_low_cents": low,
        "total_high_cents": high,
    }
