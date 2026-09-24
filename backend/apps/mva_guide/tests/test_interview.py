# apps.mva_guide.interview end to end: CLAUDE.md section 16 build step
# 6's definition of done, "a buyer's answers produce the right steps".
# Uses a real closed deal (built through the deal services, bill of sale
# signed) and the real Maryland rules fixture.
import datetime

import pytest

from apps.deals.models import DealRole
from apps.deals.tests.builders import build_deal_at
from apps.deals.tests.factories import UserFactory
from apps.mva_guide import interview
from apps.mva_guide.models import BuyerChecklist
from apps.mva_guide.tests.conftest import DEFAULT_ANSWERS, TITLING_DATE

pytestmark = pytest.mark.django_db


def generate(deal, user, titling_date=TITLING_DATE, **answer_overrides):
    return interview.generate_checklist(
        deal=deal,
        user=user,
        answers={**DEFAULT_ANSWERS, **answer_overrides},
        titling_date=titling_date,
    )


def step_codes(checklist):
    return list(checklist.steps.values_list("requirement_code", flat=True))


# --- The interview itself ---


def test_questions_are_asked_one_at_a_time_in_order():
    answers: dict[str, str] = {}
    asked = []
    while (question := interview.next_question(answers)) is not None:
        asked.append(question.key)
        answers[question.key] = next(iter(question.option_values))
    assert asked == [q.key for q in interview.QUESTIONS]
    interview.validate_answers(answers)


def test_missing_invalid_and_unknown_answers_are_refused():
    with pytest.raises(interview.InterviewError, match="Please answer"):
        interview.validate_answers({k: v for k, v in DEFAULT_ANSWERS.items() if k != "county"})
    with pytest.raises(interview.InterviewError, match="isn't one of the choices"):
        interview.validate_answers({**DEFAULT_ANSWERS, "county": "atlantis"})
    with pytest.raises(interview.InterviewError, match="Unknown question"):
        interview.validate_answers({**DEFAULT_ANSWERS, "favorite_color": "blue"})


def test_every_maryland_jurisdiction_is_a_county_option():
    counties = interview.QUESTIONS_BY_KEY["county"].option_values
    assert len(counties) == 24  # 23 counties plus Baltimore City


# --- Who gets a checklist, and when ---


def test_only_the_buyer_gets_a_checklist(closed_deal):
    seller = closed_deal.parties.get(role=DealRole.SELLER).user
    for user in (seller, UserFactory()):
        with pytest.raises(interview.InterviewError, match="Only the buyer"):
            generate(closed_deal, user)


def test_checklist_waits_until_the_deal_is_closed(rules):
    deal, _terms = build_deal_at("handoff_confirmed")
    buyer = deal.parties.get(role=DealRole.BUYER).user
    with pytest.raises(interview.InterviewError, match="closed"):
        generate(deal, buyer)


# --- Answers produce the right steps ---


def test_checklist_steps_forms_and_fees_for_a_typical_buyer(closed_deal, buyer):
    checklist = generate(closed_deal, buyer)

    assert step_codes(checklist) == [
        "seller_keeps_plates",
        "notarized_bill_of_sale",
        "gather_title_documents",
        "odometer_disclosure",
        "title_and_register",
        "emissions_veip",
    ]
    assert [s.order for s in checklist.steps.all()] == [1, 2, 3, 4, 5, 6]

    gather = checklist.steps.get(requirement_code="gather_title_documents")
    assert gather.form_number == "VR-005"
    assert checklist.steps.get(requirement_code="notarized_bill_of_sale").optional is True

    title_step = checklist.steps.get(requirement_code="title_and_register")
    fee_codes = [fee["code"] for fee in title_step.fees]
    assert fee_codes == ["title_fee", "excise_tax", "registration_class_a_3500_or_less"]

    # Every step and every number is traceable to its source.
    for step in checklist.steps.all():
        assert step.source_url.startswith("https://")
    for line in checklist.fee_estimate["lines"]:
        assert line["source_url"].startswith("https://")

    # The price comes from the agreed terms ($25,000.00), taxed at 6.5%.
    assert checklist.facts["price_cents"] == 2_500_000
    assert checklist.facts["model_year"] == 2020
    assert checklist.fee_estimate["total_low_cents"] == 20_000 + 162_500 + 12_050


def test_a_buyer_who_still_needs_everything_gets_every_step(closed_deal, buyer):
    checklist = generate(
        closed_deal,
        buyer,
        has_md_insurance="no",
        already_inspected="no",
        plates="transfer",
        active_duty_military="yes",
    )
    codes = step_codes(checklist)
    assert codes.index("get_md_insurance") < codes.index("safety_inspection") < codes.index("title_and_register")
    assert "temporary_registration" in codes
    assert "transfer_plates" in codes
    assert "active_duty_excise_exemption" in codes
    excise = next(line for line in checklist.fee_estimate["lines"] if line["code"] == "excise_tax")
    assert excise["low_cents"] == 0


def test_titling_after_the_repeal_drops_the_notarized_bill_of_sale_step(closed_deal, buyer):
    checklist = generate(closed_deal, buyer, titling_date=datetime.date(2026, 10, 1))
    assert "notarized_bill_of_sale" not in step_codes(checklist)


def test_changing_an_answer_rebuilds_the_steps_and_keeps_progress(closed_deal, buyer):
    checklist = generate(closed_deal, buyer)
    gather = checklist.steps.get(requirement_code="gather_title_documents")
    interview.set_step_completed(step=gather, user=buyer, completed=True)

    checklist = generate(closed_deal, buyer, county="garrett", has_md_insurance="no")

    assert BuyerChecklist.objects.filter(deal=closed_deal).count() == 1
    codes = step_codes(checklist)
    assert "emissions_veip" not in codes
    assert "get_md_insurance" in codes
    assert checklist.steps.get(requirement_code="gather_title_documents").completed_at is not None


def test_progress_counts_required_steps_only(closed_deal, buyer):
    checklist = generate(closed_deal, buyer, already_inspected="no")
    done, total = interview.progress(checklist)
    required = checklist.steps.filter(optional=False)
    assert (done, total) == (0, required.count())

    for step in required:
        interview.set_step_completed(step=step, user=buyer, completed=True)
    assert interview.progress(checklist) == (total, total)


def test_only_the_buyer_can_check_off_steps(closed_deal, buyer):
    checklist = generate(closed_deal, buyer)
    step = checklist.steps.first()
    seller = closed_deal.parties.get(role=DealRole.SELLER).user
    with pytest.raises(interview.InterviewError):
        interview.set_step_completed(step=step, user=seller, completed=True)


def test_editing_a_rule_later_does_not_change_an_existing_checklist(closed_deal, buyer):
    from apps.mva_guide.models import Requirement

    checklist = generate(closed_deal, buyer)
    requirement = Requirement.objects.get(code="gather_title_documents")
    requirement.step_title = "Edited in admin"
    requirement.save()

    assert checklist.steps.get(requirement_code="gather_title_documents").title != "Edited in admin"
