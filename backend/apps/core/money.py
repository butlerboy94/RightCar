# The only place money gets formatted for display on the backend side
# (CLAUDE.md section 7 rule 2). Mirrors frontend/lib/money.ts::formatCents,
# keep the two in sync if either changes. Everywhere else, amounts stay
# plain integer cents, never a float.
from decimal import Decimal


def format_cents(cents: int) -> str:
    """Formats an integer cent amount as US dollars, e.g. 3000000 ->
    "$30,000.00". Raises on a non-int so a stray float can't sneak in."""
    if not isinstance(cents, int):
        raise TypeError(f"format_cents expected an int, got {type(cents).__name__}")
    dollars = Decimal(cents) / 100
    return f"${dollars:,.2f}"
