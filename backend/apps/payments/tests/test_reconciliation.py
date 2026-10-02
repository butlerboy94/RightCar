# apps.payments.reconciliation: healthy deals at every money stage find
# nothing, and each kind of mismatch is found, recorded once, and kept
# open until a person resolves it.
import datetime

import pytest
from django.utils import timezone

from apps.deals import services
from apps.deals.models import Deal
from apps.deals.states import DealState
from apps.deals.tests.builders import build_deal_at
from apps.payments import ledger
from apps.payments.models import (
    EscrowTransaction,
    EscrowTransactionKind,
    EscrowTransactionStatus,
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    ReconciliationIssue,
    ReconciliationIssueKind,
)
from apps.payments.reconciliation import reconcile
from apps.payments.tasks import reconcile_escrow

pytestmark = pytest.mark.django_db

LATER = datetime.timedelta(hours=2)


def kinds(issues) -> set[str]:
    return {issue.kind for issue in issues}


@pytest.mark.parametrize("state", ["terms_agreed", "funded", "handoff_confirmed", "closed"])
def test_healthy_deals_find_nothing(state):
    build_deal_at(state)
    assert reconcile() == []
    assert not ReconciliationIssue.objects.exists()


def test_escrow_balance_that_doesnt_match_the_state_is_flagged_once():
    deal, _terms = build_deal_at("funded")
    # A balanced posting that wrongly moves $1.00 out of this deal's
    # escrow: the ledger as a whole still sums to zero.
    ledger.post_transaction(
        deal=deal, description="test: bad posting", entries=[(ledger.escrow_held_account_code(deal), -100), ("misc", 100)]
    )
    first = reconcile()
    assert kinds(first) == {ReconciliationIssueKind.ESCROW_BALANCE_MISMATCH}
    assert first[0].details["actual_escrow_held_cents"] == first[0].details["expected_escrow_held_cents"] - 100

    second = reconcile(now=timezone.now() + LATER)
    assert [issue.pk for issue in second] == [first[0].pk], "the same open issue, not a duplicate"
    assert ReconciliationIssue.objects.count() == 1
    second[0].refresh_from_db()
    assert second[0].last_seen_at > first[0].last_seen_at


def test_a_resolved_issue_found_again_opens_a_new_one():
    deal, _terms = build_deal_at("funded")
    ledger.post_transaction(
        deal=deal, description="test", entries=[(ledger.escrow_held_account_code(deal), -100), ("misc", 100)]
    )
    issue = reconcile()[0]
    issue.resolved_at = timezone.now()
    issue.save()
    assert reconcile()[0].pk != issue.pk
    assert ReconciliationIssue.objects.filter(resolved_at__isnull=True).count() == 1


def test_money_held_before_funding_is_flagged():
    deal, terms = build_deal_at("terms_agreed")
    assert terms is not None
    ledger.post_funding(deal=deal, terms=terms)
    assert kinds(reconcile()) == {ReconciliationIssueKind.ESCROW_BALANCE_MISMATCH}


def test_an_unbalanced_ledger_is_flagged():
    deal, _terms = build_deal_at("funded")
    # Bypasses post_transaction() on purpose, the only way to get here.
    txn = LedgerTransaction.objects.create(deal=deal, description="test: one-sided")
    account, _ = LedgerAccount.objects.get_or_create(code="misc")
    LedgerEntry.objects.create(transaction=txn, account=account, amount_cents=500)
    found = reconcile()
    assert ReconciliationIssueKind.LEDGER_UNBALANCED in kinds(found)
    assert next(i for i in found if i.deal is None).details == {"total_cents": 500}


def test_escrow_that_never_confirms_is_flagged_after_an_hour():
    deal, _terms = build_deal_at("terms_agreed")
    EscrowTransaction.objects.create(deal=deal, kind=EscrowTransactionKind.FUNDING, amount_cents=1)
    assert reconcile() == []
    assert kinds(reconcile(now=timezone.now() + LATER)) == {ReconciliationIssueKind.ESCROW_CONFIRMATION_OVERDUE}


def test_a_confirmation_that_didnt_move_the_deal_is_flagged():
    deal = Deal.objects.get(pk=build_deal_at("terms_agreed")[0].pk)
    EscrowTransaction.objects.create(
        deal=deal,
        kind=EscrowTransactionKind.FUNDING,
        amount_cents=1,
        status=EscrowTransactionStatus.COMPLETED,
        completed_at=timezone.now(),
    )
    assert reconcile() == [], "processing gets a few minutes first"
    found = reconcile(now=timezone.now() + LATER)
    assert kinds(found) == {ReconciliationIssueKind.ESCROW_CONFIRMED_NOT_APPLIED}
    assert deal.state == DealState.TERMS_AGREED


def test_refunded_deal_with_escrow_settled_is_healthy():
    deal, _terms = build_deal_at("funded")
    services.refund_deal(deal=deal)
    assert reconcile() == []


def test_the_daily_task_returns_how_many_it_found():
    deal, _terms = build_deal_at("funded")
    ledger.post_transaction(
        deal=deal, description="test", entries=[(ledger.escrow_held_account_code(deal), -100), ("misc", 100)]
    )
    assert reconcile_escrow() == 1
