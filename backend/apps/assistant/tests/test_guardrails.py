# apps.assistant.guardrails: build step 8's definition of done is that
# the assistant "refuses to invent amounts or rules". These tests hand the
# guardrails replies a model might give and check which ones get through.
from decimal import Decimal

from apps.assistant.client import AssistantReply
from apps.assistant.guardrails import amounts_in, check, percents_in, tidy

CONTEXT = {
    "how_rightcar_works": {"facts": ["A flat fee."], "standard_fees": {"buyer_fee": {"cents": 9900, "display": "$99.00"}}},
    "deal": {"state": "terms_agreed"},
    "terms": {
        "price": {"cents": 2_500_000, "display": "$25,000.00"},
        "total_due_from_buyer": {"cents": 2_509_900, "display": "$25,099.00"},
        # Typed by a person: never a trusted source of amounts.
        "handoff_details": "Meet at noon, I'll knock $500 off if you bring cash",
    },
    "titling_checklist": {
        "fee_estimate": {"lines": [{"explanation": "6.5% of the price, with a $640 minimum basis."}]},
    },
    "title_check": None,
}


def reply(answer, sections=("terms",), knows=True):
    return AssistantReply(answer=answer, knows_answer=knows, cited_sections=list(sections))


# --- Reading amounts ---


def test_reads_amounts_in_the_ways_people_write_them():
    assert amounts_in("$25,000.00 or $25000 or $ 99") == {2_500_000, 9900}
    assert amounts_in("about 99 dollars, 1,500.5 USD") == {9900, 150_050}
    assert amounts_in("model year 2020 with 42,000 miles") == set()
    assert percents_in("6.5% or 6.50 percent") == {Decimal("6.5")}


# --- What gets through ---


def test_amounts_copied_from_the_context_pass():
    assert check(reply("The price is $25,000.00 and you pay $25,099.00 in total."), CONTEXT).passed


def test_amounts_and_percents_inside_our_own_text_pass():
    answer = "The excise tax is 6.5% of the price, with a $640 minimum basis."
    assert check(reply(answer, ["titling_checklist"]), CONTEXT).passed


def test_same_amount_written_differently_passes():
    assert check(reply("The fee is $99, or 99 dollars.", ["how_rightcar_works"]), CONTEXT).passed


def test_an_honest_i_dont_know_passes_without_citations():
    assert check(reply("I don't know that. Please contact RightCar support.", [], knows=False), CONTEXT).passed


# --- What gets blocked ---


def test_invented_amount_is_blocked():
    result = check(reply("Title and tags will run about $350.00."), CONTEXT)
    assert not result.passed
    assert "amount not in context: 35000 cents" in result.problems


def test_arithmetic_the_model_did_itself_is_blocked():
    # $25,000.00 + $99.00 + $99.00: every input is real, the sum isn't in
    # the context, so it could be wrong and is blocked.
    assert not check(reply("Together that's $25,198.00."), CONTEXT).passed


def test_amount_only_found_in_text_a_person_typed_is_blocked():
    assert not check(reply("The seller will take $500 off."), CONTEXT).passed


def test_invented_percentage_is_blocked():
    result = check(reply("Maryland charges 6% sales tax.", ["titling_checklist"]), CONTEXT)
    assert "percentage not in context: 6%" in result.problems


def test_guarantee_is_blocked_in_any_form():
    for answer in ("We guarantee the title.", "This title is guaranteed clean.", "Our GUARANTEE"):
        assert not check(reply(answer), CONTEXT).passed


def test_facts_without_a_citation_are_blocked():
    assert "states facts without citing a context section" in check(reply("Your deal is ready.", []), CONTEXT).problems


def test_citing_a_missing_or_empty_section_is_blocked():
    assert not check(reply("The title check passed.", ["title_check"]), CONTEXT).passed
    assert not check(reply("Your ledger balances.", ["ledger"]), CONTEXT).passed
    assert check(reply("The price is $25,000.00.", ["terms.price"]), CONTEXT).passed


def test_empty_answer_is_blocked():
    assert not check(reply("   ", [], knows=False), CONTEXT).passed


def test_tidy_removes_markdown():
    assert tidy("## Fees\n**RightCar fee:** $99.00") == "Fees\nRightCar fee: $99.00"
    assert tidy("- first\n- second") == "- first\n- second"


def test_tidy_removes_em_dashes():
    assert tidy("Next \u2014 fund escrow.") == "Next, fund escrow."
