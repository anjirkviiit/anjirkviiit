from decimal import Decimal

from backend.app.services.billing import money


def test_money_uses_commercial_rounding() -> None:
    assert money(Decimal("10.125")) == Decimal("10.13")
    assert money(Decimal("10.124")) == Decimal("10.12")
