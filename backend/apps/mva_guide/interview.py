# The buyer's TurboTax-style interview (CLAUDE.md section 10): a few
# plain-language questions, then a personal checklist of the exact steps,
# forms, estimated fees, and order for titling and registering the car in
# Maryland.
#
# The questions live here in code because they shape the UI and the
# rule language (engine.py validates every Requirement condition against
# QUESTIONS_BY_KEY). The answers' consequences live entirely in the rules
# data, so adding a Maryland rule never touches this file, only adding a
# new kind of question does.
#
# Nothing here is legal advice, the checklist UI says so (CLAUDE.md
# section 10).
import datetime
from dataclasses import dataclass

from django.db import transaction as db_transaction
from django.utils import timezone

from apps.deals.models import Deal, DealRole
from apps.deals.states import DealState

from . import engine
from .models import BuyerChecklist, ChecklistStep


class InterviewError(Exception):
    """An answer is missing or invalid, or the checklist can't be built
    for this deal or user yet. The message is written for the buyer."""


@dataclass(frozen=True)
class Question:
    key: str
    prompt: str
    help_text: str
    options: tuple[tuple[str, str], ...]  # (value, label)

    @property
    def option_values(self) -> set[str]:
        return {value for value, _label in self.options}


# Maryland's 23 counties plus Baltimore City. Used for emissions testing
# (VEIP), which depends on where the car is registered.
_MARYLAND_JURISDICTIONS = (
    ("allegany", "Allegany County"),
    ("anne_arundel", "Anne Arundel County"),
    ("baltimore_city", "Baltimore City"),
    ("baltimore_county", "Baltimore County"),
    ("calvert", "Calvert County"),
    ("caroline", "Caroline County"),
    ("carroll", "Carroll County"),
    ("cecil", "Cecil County"),
    ("charles", "Charles County"),
    ("dorchester", "Dorchester County"),
    ("frederick", "Frederick County"),
    ("garrett", "Garrett County"),
    ("harford", "Harford County"),
    ("howard", "Howard County"),
    ("kent", "Kent County"),
    ("montgomery", "Montgomery County"),
    ("prince_georges", "Prince George's County"),
    ("queen_annes", "Queen Anne's County"),
    ("st_marys", "St. Mary's County"),
    ("somerset", "Somerset County"),
    ("talbot", "Talbot County"),
    ("washington", "Washington County"),
    ("wicomico", "Wicomico County"),
    ("worcester", "Worcester County"),
)

QUESTIONS: tuple[Question, ...] = (
    Question(
        key="county",
        prompt="Where in Maryland will the car be registered?",
        help_text="Usually the county (or Baltimore City) where you live. Some areas require an emissions test.",
        options=_MARYLAND_JURISDICTIONS,
    ),
    Question(
        key="has_md_insurance",
        prompt="Do you already have Maryland auto insurance on this car?",
        help_text="You need it before you can register the car.",
        options=(("yes", "Yes, it's insured"), ("no", "Not yet")),
    ),
    Question(
        key="already_inspected",
        prompt="Has the car passed a Maryland Safety Inspection in the last 90 days?",
        help_text="The seller may have had it done. The certificate is only good for 90 days.",
        options=(("yes", "Yes"), ("no", "No"), ("not_sure", "I'm not sure")),
    ),
    Question(
        key="plates",
        prompt="Are you getting new plates, or moving plates from a car you no longer own?",
        help_text=(
            "The seller keeps their plates. You can move your own Maryland plates to this car if it's "
            "titled in the same name the plates were issued to."
        ),
        options=(("new", "New plates"), ("transfer", "Move my existing Maryland plates")),
    ),
    Question(
        key="vehicle_weight",
        prompt="What is the car's shipping weight?",
        help_text="It sets the registration fee. If you don't know, we'll show the range.",
        options=(
            ("3500_or_less", "3,500 lbs or less"),
            ("3501_to_3700", "3,501 to 3,700 lbs"),
            ("over_3700", "Over 3,700 lbs"),
            ("not_sure", "I'm not sure"),
        ),
    ),
    Question(
        key="fuel_type",
        prompt="What powers the car?",
        help_text="Diesel and fully electric cars don't need an emissions test.",
        options=(("gas_or_hybrid", "Gas or hybrid"), ("diesel", "Diesel"), ("electric", "Fully electric")),
    ),
    Question(
        key="active_duty_military",
        prompt="Are you an active-duty service member titling the car in your own name?",
        help_text="Active-duty service members don't pay Maryland's excise tax, with proof of status.",
        options=(("no", "No"), ("yes", "Yes")),
    ),
)

QUESTIONS_BY_KEY: dict[str, Question] = {question.key: question for question in QUESTIONS}


def next_question(answers: dict[str, str]) -> Question | None:
    """The first question not yet answered, one at a time like a
    TurboTax interview. None once every question has an answer."""
    for question in QUESTIONS:
        if question.key not in answers:
            return question
    return None


def validate_answers(answers: dict[str, str]) -> dict[str, str]:
    """Every question answered with one of its options, nothing extra.
    Returns a clean copy."""
    unknown = set(answers) - set(QUESTIONS_BY_KEY)
    if unknown:
        raise InterviewError(f"Unknown question(s): {', '.join(sorted(unknown))}.")
    clean: dict[str, str] = {}
    for question in QUESTIONS:
        value = answers.get(question.key)
        if value is None:
            raise InterviewError(f"Please answer: {question.prompt}")
        if value not in question.option_values:
            raise InterviewError(f"That isn't one of the choices for: {question.prompt}")
        clean[question.key] = value
    return clean


def facts_for_deal(
    deal: Deal, answers: dict[str, str], *, titling_date: datetime.date | None = None
) -> engine.Facts:
    """The deal facts the rules are evaluated against. Price comes from
    the agreed terms (CLAUDE.md section 7 rule 6), the sale date from the
    signed bill of sale, the model year from the decoded VIN."""
    # Local imports: these apps import apps.deals, and mva_guide should
    # stay importable without pulling in the whole deal pipeline.
    from apps.documents.models import DocumentKind
    from apps.documents.services import current_document
    from apps.vehicles.models import Vehicle

    terms = deal.terms_versions.first()  # DealTerms.Meta.ordering is -version
    if terms is None:
        raise InterviewError("This deal has no agreed terms.")

    bill_of_sale = current_document(deal, DocumentKind.BILL_OF_SALE)
    if bill_of_sale is not None and bill_of_sale.data.get("sale_date"):
        sale_date = datetime.date.fromisoformat(bill_of_sale.data["sale_date"])
    else:
        raise InterviewError("The bill of sale hasn't been generated for this deal yet.")

    vehicle = Vehicle.objects.filter(deal=deal).first()
    return engine.Facts(
        sale_date=sale_date,
        titling_date=titling_date or timezone.localdate(),
        price_cents=terms.price_cents,
        model_year=vehicle.year if vehicle else None,
        answers=answers,
    )


@db_transaction.atomic
def generate_checklist(
    *, deal: Deal, user, answers: dict[str, str], titling_date: datetime.date | None = None
) -> BuyerChecklist:
    """Builds (or rebuilds, when the buyer changes an answer) the buyer's
    checklist. Steps that still apply keep their completed state, steps
    that no longer apply are removed, new ones are added.

    titling_date defaults to today. It decides which rules apply (a rule
    repealed before the buyer titles the car isn't shown), except for
    rules judged by the sale date, like the excise tax."""
    if deal.state != DealState.CLOSED:
        raise InterviewError("Your titling checklist opens once the deal is closed.")
    buyer_party = deal.parties.filter(role=DealRole.BUYER).first()
    if buyer_party is None or buyer_party.user_id != user.pk:
        raise InterviewError("Only the buyer on this deal has a titling checklist.")

    clean_answers = validate_answers(answers)
    facts = facts_for_deal(deal, clean_answers, titling_date=titling_date)
    ruleset = engine.active_ruleset("MD")
    requirements = engine.applicable_requirements(ruleset, facts)
    lines = engine.estimate_fees(ruleset, facts)
    snapshot = engine.fee_estimate_snapshot(lines)
    lines_by_code = {line["code"]: line for line in snapshot["lines"]}

    checklist, _created = BuyerChecklist.objects.update_or_create(
        deal=deal,
        defaults={
            "buyer": user,
            "ruleset": ruleset,
            "answers": clean_answers,
            "facts": facts.as_dict(),
            "fee_estimate": snapshot,
            "generated_at": timezone.now(),
        },
    )

    completed = dict(
        checklist.steps.exclude(completed_at__isnull=True).values_list("requirement_code", "completed_at")
    )
    checklist.steps.all().delete()
    for position, requirement in enumerate(requirements, start=1):
        ChecklistStep.objects.create(
            checklist=checklist,
            requirement=requirement,
            requirement_code=requirement.code,
            order=position,
            title=requirement.step_title,
            explanation=requirement.explanation,
            form_number=requirement.form_number,
            form_url=requirement.form_url,
            optional=requirement.optional,
            fees=_fees_for_step(requirement.fee_codes, lines_by_code),
            source_url=requirement.source_url,
            source_title=requirement.source_title,
            completed_at=completed.get(requirement.code),
        )
    return checklist


def _fees_for_step(fee_codes: list[str], lines_by_code: dict[str, dict]) -> list[dict]:
    """The estimated fee lines for one step. A step may name several
    registration codes (only one applies to a given buyer, or the ranged
    'registration_class_a' line when they weren't sure of the weight),
    so codes without a line for this buyer are simply skipped."""
    fees = [lines_by_code[code] for code in fee_codes if code in lines_by_code]
    if any(code.startswith("registration_class_a") for code in fee_codes) and "registration_class_a" in lines_by_code:
        fees.append(lines_by_code["registration_class_a"])
    return fees


def set_step_completed(*, step: ChecklistStep, user, completed: bool) -> ChecklistStep:
    """The buyer checks a step off (or un-checks it)."""
    if step.checklist.buyer_id != user.pk:
        raise InterviewError("Only the buyer can update this checklist.")
    step.completed_at = timezone.now() if completed else None
    step.save(update_fields=["completed_at", "updated_at"])
    return step


def progress(checklist: BuyerChecklist) -> tuple[int, int]:
    """(completed, total) counting required steps only, optional steps
    never hold back a checklist from being finished."""
    required = checklist.steps.filter(optional=False)
    return required.exclude(completed_at__isnull=True).count(), required.count()
