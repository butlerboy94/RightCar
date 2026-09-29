# Fixtures for the assistant tests. The Maryland rules and a closed deal
# come from the rules engine's own fixtures, so the checklist in the
# context is built exactly the way a real buyer's is.
from apps.mva_guide.tests.conftest import buyer, closed_deal, rules  # noqa: F401  (pytest fixtures)
