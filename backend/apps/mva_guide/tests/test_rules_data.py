# CLAUDE.md section 16 build step 6, second half of its definition of
# done: every rule has a source. Checked two ways: the database refuses a
# rule without one, and every rule in the shipped fixture has a complete,
# official source and a well-formed condition.
import pytest
from django.db import IntegrityError, transaction

from apps.mva_guide import engine
from apps.mva_guide.models import FeeKind, FeeRule, Requirement

pytestmark = pytest.mark.django_db

# Official sources only: the MVA, the Maryland General Assembly, and the
# federal eCFR (odometer rules are federal).
OFFICIAL_SOURCE_PREFIXES = (
    "https://mva.maryland.gov/",
    "https://mgaleg.maryland.gov/",
    "https://www.ecfr.gov/",
)


def all_rules():
    return [*FeeRule.objects.all(), *Requirement.objects.all()]


def test_every_rule_has_an_official_source_quote_and_dates(rules):
    loaded = all_rules()
    assert len(loaded) == 18
    for rule in loaded:
        assert rule.source_url.startswith(OFFICIAL_SOURCE_PREFIXES), rule.code
        assert rule.source_title.strip(), rule.code
        assert len(rule.source_quote) > 40, rule.code
        assert rule.source_checked_on is not None, rule.code
        assert rule.effective_from is not None, rule.code
        assert rule.explanation.strip(), rule.code


def test_every_requirement_condition_is_valid(rules):
    for requirement in Requirement.objects.all():
        engine.validate_condition(requirement.conditions)
        requirement.full_clean()


def test_every_fee_code_a_requirement_names_exists(rules):
    fee_codes = set(FeeRule.objects.values_list("code", flat=True))
    for requirement in Requirement.objects.all():
        assert set(requirement.fee_codes) <= fee_codes, requirement.code


def test_amounts_are_integer_cents_never_floats(rules):
    for fee in FeeRule.objects.all():
        if fee.kind == FeeKind.FLAT:
            assert isinstance(fee.amount_cents, int)
        else:
            assert isinstance(fee.rate_basis_points, int)


def _rule_kwargs(rules, **overrides):
    values = dict(
        ruleset=rules,
        code="test_rule",
        name="Test",
        explanation="Test",
        effective_from="2026-01-01",
        source_url="https://mva.maryland.gov/example",
        source_title="Example",
        source_quote="Example quote",
        source_checked_on="2026-09-24",
        kind=FeeKind.FLAT,
        amount_cents=100,
    )
    values.update(overrides)
    return values


@pytest.mark.parametrize("missing", ["source_url", "source_title", "source_quote"])
def test_database_refuses_a_rule_without_a_source(rules, missing):
    with pytest.raises(IntegrityError), transaction.atomic():
        FeeRule.objects.create(**_rule_kwargs(rules, **{missing: ""}))


def test_database_refuses_an_effective_range_that_ends_before_it_starts(rules):
    with pytest.raises(IntegrityError), transaction.atomic():
        FeeRule.objects.create(**_rule_kwargs(rules, effective_to="2025-12-31"))


def test_database_refuses_a_percentage_fee_without_a_rate(rules):
    with pytest.raises(IntegrityError), transaction.atomic():
        FeeRule.objects.create(**_rule_kwargs(rules, kind=FeeKind.PERCENT_OF_PRICE, amount_cents=None))
