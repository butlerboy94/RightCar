# apps.mva_guide.engine against the real Maryland rules: the condition
# language, effective dates (including the October 1, 2026 repeal), and
# fee estimates computed in integer cents from rule data.
import datetime

import pytest

from apps.mva_guide import engine
from apps.mva_guide.models import FeeRule
from apps.mva_guide.tests.conftest import make_facts

pytestmark = pytest.mark.django_db


def codes(requirements):
    return [r.code for r in requirements]


def lines_by_code(lines):
    return {line.code: line for line in lines}


# --- Condition language ---


@pytest.mark.parametrize(
    "condition",
    [
        {"answer": "no_such_question", "equals": "x"},
        {"answer": "plates", "equals": "not_an_option"},
        {"answer": "plates", "in": "transfer"},
        {"answer": "plates"},
        {"all": []},
        {"all": [{}], "any": [{}]},
        {"model_year_at_least": "2011"},
        {"vehicle_color": "red"},
        ["not", "a", "dict"],
    ],
)
def test_malformed_conditions_are_rejected(condition):
    with pytest.raises(engine.RuleError):
        engine.validate_condition(condition)


def test_condition_combinators():
    facts = make_facts(model_year=2015, answers={"plates": "transfer"})
    assert engine.evaluate_condition({}, facts)
    assert engine.evaluate_condition({"answer": "plates", "equals": "transfer"}, facts)
    assert engine.evaluate_condition(
        {"all": [{"model_year_at_least": 2011}, {"not": {"model_year_at_most": 2010}}]}, facts
    )
    assert engine.evaluate_condition({"any": [{"model_year_at_most": 2000}, {"model_year_at_least": 2015}]}, facts)
    assert not engine.evaluate_condition({"answer": "county", "not_in": ["montgomery"]}, facts)


def test_unknown_model_year_makes_comparisons_false_so_negated_steps_show():
    facts = make_facts(model_year=None)
    assert not engine.evaluate_condition({"model_year_at_most": 2010}, facts)
    assert engine.evaluate_condition({"not": {"model_year_at_most": 2010}}, facts)


def test_vehicle_age_is_sale_year_minus_model_year():
    assert engine.evaluate_condition({"vehicle_age_at_least": 7}, make_facts(model_year=2019))
    assert not engine.evaluate_condition({"vehicle_age_at_least": 7}, make_facts(model_year=2020))


# --- Which requirements apply ---


def test_baseline_buyer_gets_the_core_steps(rules):
    result = codes(engine.applicable_requirements(rules, make_facts()))
    assert result == [
        "seller_keeps_plates",
        "notarized_bill_of_sale",
        "gather_title_documents",
        "odometer_disclosure",
        "title_and_register",
        "emissions_veip",
    ]


def test_answers_add_the_steps_they_should(rules):
    facts = make_facts(
        answers={
            "has_md_insurance": "no",
            "already_inspected": "not_sure",
            "plates": "transfer",
            "active_duty_military": "yes",
        }
    )
    result = codes(engine.applicable_requirements(rules, facts))
    for expected in (
        "get_md_insurance",
        "safety_inspection",
        "temporary_registration",
        "transfer_plates",
        "active_duty_excise_exemption",
    ):
        assert expected in result


@pytest.mark.parametrize(
    "answers, model_year, expected",
    [
        ({"county": "montgomery"}, 2020, True),
        ({"county": "garrett"}, 2020, False),  # not a VEIP jurisdiction
        ({"county": "montgomery", "fuel_type": "electric"}, 2020, False),
        ({"county": "montgomery", "fuel_type": "diesel"}, 2020, False),
        ({"county": "montgomery"}, 1995, False),  # 1995 or older is exempt
        ({"county": "montgomery"}, None, True),  # unknown year: show it
    ],
)
def test_emissions_step(rules, answers, model_year, expected):
    result = codes(engine.applicable_requirements(rules, make_facts(model_year=model_year, answers=answers)))
    assert ("emissions_veip" in result) is expected


@pytest.mark.parametrize("model_year, expected", [(2011, True), (2024, True), (2010, False), (None, True)])
def test_odometer_disclosure_step_follows_the_federal_model_year_rule(rules, model_year, expected):
    result = codes(engine.applicable_requirements(rules, make_facts(model_year=model_year)))
    assert ("odometer_disclosure" in result) is expected


def test_notarized_bill_of_sale_step_ends_with_the_october_2026_repeal(rules):
    before = make_facts(titling_date=datetime.date(2026, 9, 30))
    after = make_facts(titling_date=datetime.date(2026, 10, 1))
    assert "notarized_bill_of_sale" in codes(engine.applicable_requirements(rules, before))
    assert "notarized_bill_of_sale" not in codes(engine.applicable_requirements(rules, after))


def test_notarized_bill_of_sale_step_only_for_cars_under_seven_years(rules):
    old_car = make_facts(model_year=2019)
    assert "notarized_bill_of_sale" not in codes(engine.applicable_requirements(rules, old_car))


# --- Fees ---


def test_baseline_fee_estimate(rules):
    lines = engine.estimate_fees(rules, make_facts(price_cents=2_500_000))
    by_code = lines_by_code(lines)
    assert by_code["title_fee"].low_cents == 20_000
    # 6.5% of $25,000.00
    assert by_code["excise_tax"].low_cents == 162_500
    assert by_code["registration_class_a_3500_or_less"].low_cents == 12_050
    # Inspected already, so no temporary registration line.
    assert "temporary_registration" not in by_code
    assert engine.total_cents(lines) == (194_550, 194_550)
    for line in lines:
        assert line.source_url and line.source_title


def test_excise_tax_rounds_half_up_to_the_cent(rules):
    # Prices above the $640 minimum basis, so the price itself is taxed.
    # 6.5% of $1,000.07 = $65.00455 -> $65.00
    by_code = lines_by_code(engine.estimate_fees(rules, make_facts(price_cents=100_007)))
    assert by_code["excise_tax"].low_cents == 6_500
    # 6.5% of $1,000.10 = $65.0065 -> $65.01
    by_code = lines_by_code(engine.estimate_fees(rules, make_facts(price_cents=100_010)))
    assert by_code["excise_tax"].low_cents == 6_501


def test_excise_tax_uses_the_640_dollar_minimum_basis(rules):
    by_code = lines_by_code(engine.estimate_fees(rules, make_facts(price_cents=30_000)))
    # 6.5% of $640.00, not of the $300.00 price
    assert by_code["excise_tax"].low_cents == 4_160


def test_active_duty_waives_the_excise_tax(rules):
    by_code = lines_by_code(engine.estimate_fees(rules, make_facts(answers={"active_duty_military": "yes"})))
    assert by_code["excise_tax"].low_cents == 0
    assert "DD-214" in by_code["excise_tax"].explanation


def test_unknown_weight_shows_the_registration_range(rules):
    lines = engine.estimate_fees(rules, make_facts(answers={"vehicle_weight": "not_sure"}))
    registration = lines_by_code(lines)["registration_class_a"]
    assert (registration.low_cents, registration.high_cents) == (12_050, 19_150)
    assert registration.is_range
    low, high = engine.total_cents(lines)
    assert high - low == 19_150 - 12_050


def test_plate_transfer_replaces_the_registration_fee(rules):
    by_code = lines_by_code(engine.estimate_fees(rules, make_facts(answers={"plates": "transfer"})))
    assert by_code["tag_transfer"].low_cents == 1_500
    assert not any(code.startswith("registration_class_a") for code in by_code)


def test_temporary_registration_is_shown_but_not_totaled(rules):
    lines = engine.estimate_fees(rules, make_facts(answers={"already_inspected": "no"}))
    temporary = lines_by_code(lines)["temporary_registration"]
    assert temporary.low_cents == 5_000
    assert not temporary.included_in_total
    assert engine.total_cents(lines) == (194_550, 194_550)


def test_excise_tax_is_judged_by_the_sale_date(rules):
    # No excise rule is loaded before 2025-07-01, so a sale before then is
    # refused rather than taxed at a guessed rate.
    with pytest.raises(engine.RuleError, match="excise_tax"):
        engine.estimate_fees(rules, make_facts(sale_date=datetime.date(2025, 6, 30)))


def test_a_new_rule_version_takes_over_on_its_effective_date(rules):
    """How a law change is recorded: end the old row, add a new one."""
    old = FeeRule.objects.get(code="title_fee")
    old.effective_to = datetime.date(2026, 12, 31)
    old.save()
    FeeRule.objects.create(
        ruleset=rules,
        code="title_fee",
        name=old.name,
        explanation=old.explanation,
        kind=old.kind,
        amount_cents=25_000,
        effective_from=datetime.date(2027, 1, 1),
        source_url=old.source_url,
        source_title="Hypothetical future fee schedule",
        source_quote="Hypothetical: title certificate $250 effective January 1, 2027.",
        source_checked_on=datetime.date(2026, 9, 24),
    )
    december = lines_by_code(engine.estimate_fees(rules, make_facts(titling_date=datetime.date(2026, 12, 31))))
    january = lines_by_code(engine.estimate_fees(rules, make_facts(titling_date=datetime.date(2027, 1, 1))))
    assert december["title_fee"].low_cents == 20_000
    assert january["title_fee"].low_cents == 25_000


def test_overlapping_rule_versions_are_refused(rules):
    old = FeeRule.objects.get(code="title_fee")
    FeeRule.objects.create(
        ruleset=rules,
        code="title_fee",
        name=old.name,
        explanation=old.explanation,
        kind=old.kind,
        amount_cents=1,
        effective_from=datetime.date(2026, 1, 1),
        source_url=old.source_url,
        source_title=old.source_title,
        source_quote=old.source_quote,
        source_checked_on=old.source_checked_on,
    )
    with pytest.raises(engine.RuleError, match="More than one"):
        engine.estimate_fees(rules, make_facts())
