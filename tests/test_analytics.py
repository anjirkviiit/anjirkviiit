from datetime import date
from decimal import Decimal

from backend.app.services.analytics import linear_forecast, visit_risk


def test_linear_forecast_extends_monthly_growth() -> None:
    history = [
        (date(2026, 1, 1), Decimal("1000")),
        (date(2026, 2, 1), Decimal("1200")),
        (date(2026, 3, 1), Decimal("1400")),
    ]

    assert linear_forecast(history, 2) == [
        ("2026-04", Decimal("1600.00")),
        ("2026-05", Decimal("1800.00")),
    ]


def test_linear_forecast_never_returns_negative_sales() -> None:
    history = [
        (date(2026, 1, 1), Decimal("100")),
        (date(2026, 2, 1), Decimal("0")),
    ]

    assert linear_forecast(history, 1)[0][1] == Decimal("0.00")


def test_visit_risk_segments_clients() -> None:
    assert visit_risk(10, None) == "new"
    assert visit_risk(20, 30) == "active"
    assert visit_risk(35, 30) == "due"
    assert visit_risk(50, 30) == "overdue"
