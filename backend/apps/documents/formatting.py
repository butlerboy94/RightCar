# Display formatting for values printed on documents. Kept in one place
# so the bill of sale, the odometer disclosure, and the signature
# certificate all show dates the same way. Money formatting is not here,
# it always goes through apps.core.money (CLAUDE.md section 7 rule 2).
from datetime import date, datetime

from django.utils import timezone


def format_date(value: date) -> str:
    """September 24, 2026"""
    return f"{value:%B} {value.day}, {value.year}"


def format_datetime(value: datetime) -> str:
    """September 24, 2026 at 3:05 PM ET. Always shown in Maryland time
    (settings.TIME_ZONE), whatever the server's own clock zone is."""
    local = timezone.localtime(value)
    hour = local.hour % 12 or 12
    return f"{format_date(local.date())} at {hour}:{local:%M} {local:%p} ET"


def format_miles(miles: int) -> str:
    """42,000"""
    return f"{miles:,}"
