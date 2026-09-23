import pytest

from apps.core.money import format_cents


def test_format_cents_formats_dollars_and_cents():
    assert format_cents(3_000_000) == "$30,000.00"
    assert format_cents(9_900) == "$99.00"
    assert format_cents(0) == "$0.00"


def test_format_cents_rejects_a_float():
    with pytest.raises(TypeError):
        format_cents(99.0)  # type: ignore[arg-type]
