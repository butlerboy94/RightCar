# Sanity checks on the state graph itself: shape, not behavior. Behavior
# (whether a specific move is actually allowed for a specific deal) is
# covered in test_guards.py and test_transitions.py.
from apps.deals.guards import GUARDS
from apps.deals.states import ALLOWED_TRANSITIONS, TERMINAL_STATES, DealState


def test_every_state_has_a_transitions_entry():
    for state in DealState.values:
        assert state in ALLOWED_TRANSITIONS, f"{state} is missing from ALLOWED_TRANSITIONS"


def test_every_edge_points_at_a_real_state():
    valid_states = set(DealState.values)
    for state, edges in ALLOWED_TRANSITIONS.items():
        for edge in edges:
            assert edge in valid_states, f"{state} points at unknown state {edge}"


def test_terminal_states_have_no_outgoing_edges():
    assert TERMINAL_STATES == {
        DealState.CLOSED,
        DealState.CANCELLED,
        DealState.EXPIRED,
        DealState.REFUNDED,
    }
    for state in TERMINAL_STATES:
        assert ALLOWED_TRANSITIONS[state] == frozenset()


def test_funded_can_no_longer_simply_cancel():
    # CLAUDE.md section 6.2: once funds are in escrow, a deal goes through
    # refunded instead, the money path stays explicit.
    assert DealState.CANCELLED not in ALLOWED_TRANSITIONS[DealState.FUNDED]
    assert DealState.REFUNDED in ALLOWED_TRANSITIONS[DealState.FUNDED]


def test_every_reachable_non_terminal_state_has_a_guard():
    # Every state that is the TARGET of at least one edge should have an
    # entry in GUARDS, so transition() always has something to call (even
    # if that guard is a documented no-op, see guards.py).
    target_states = {edge for edges in ALLOWED_TRANSITIONS.values() for edge in edges}
    for state in target_states:
        assert state in GUARDS, f"{state} is reachable but has no guard registered"
