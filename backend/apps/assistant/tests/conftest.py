# Fixtures for the assistant tests. The Maryland rules and a closed deal
# come from the rules engine's own fixtures, so the checklist in the
# context is built exactly the way a real buyer's is.
import pytest

from apps.assistant.client import MockAssistantClient
from apps.mva_guide.tests.conftest import buyer, closed_deal, rules  # noqa: F401  (pytest fixtures)


@pytest.fixture(autouse=True)
def _fresh_mock_script():
    """Scripted mock replies never leak from one test into the next."""
    MockAssistantClient.reset()
    yield
    MockAssistantClient.reset()
