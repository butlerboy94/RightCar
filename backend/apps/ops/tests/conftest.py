# Shared setup for the ops tests: deals at a given state, and the people
# who look at them (a superuser, an "Ops" group member, plain staff).
import pytest
from django.contrib.auth.models import Group

from apps.deals.models import Deal
from apps.deals.tests.builders import build_deal_at
from apps.deals.tests.factories import UserFactory
from apps.integrations.models import OutboxMessage, OutboxMessageStatus


def deal_at(state: str) -> Deal:
    """A deal at state, built through the real services. The builders
    take shortcuts past some steps (the vehicle check, document
    generation) whose queued messages would otherwise still be waiting.
    Dropping them means draining the outbox in a test only delivers
    what that test itself asked for."""
    deal, _terms = build_deal_at(state)
    OutboxMessage.objects.filter(status=OutboxMessageStatus.PENDING).delete()
    deal.refresh_from_db()
    return deal


@pytest.fixture
def ops_user(db):
    """Staff in the "Ops" group (made by apps/ops/migrations/0002), not a
    superuser, the account ops would actually use."""
    user = UserFactory(is_staff=True)
    user.groups.add(Group.objects.get(name="Ops"))
    return user


@pytest.fixture
def ops_client(client, ops_user):
    client.force_login(ops_user)
    return client
