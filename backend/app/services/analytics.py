from datetime import date
from decimal import Decimal


def linear_forecast(
    history: list[tuple[date, Decimal]], periods: int = 3
) -> list[tuple[str, Decimal]]:
    """Forecast monthly sales with a dependency-free least-squares trend."""
    if not history:
        return []
    values = [float(value) for _, value in history]
    count = len(values)
    x_mean = (count - 1) / 2
    y_mean = sum(values) / count
    denominator = sum((x - x_mean) ** 2 for x in range(count))
    slope = (
        sum((x - x_mean) * (y - y_mean) for x, y in enumerate(values)) / denominator
        if denominator
        else 0
    )
    intercept = y_mean - slope * x_mean
    year, month = history[-1][0].year, history[-1][0].month
    result = []
    for offset in range(1, periods + 1):
        month += 1
        if month == 13:
            year, month = year + 1, 1
        predicted = max(0, intercept + slope * (count - 1 + offset))
        result.append(
            (f"{year:04d}-{month:02d}", Decimal(str(predicted)).quantize(Decimal("0.01")))
        )
    return result


def visit_risk(days_since_last_visit: int, average_interval_days: float | None) -> str:
    if average_interval_days is None:
        return "new"
    if days_since_last_visit > average_interval_days * 1.5:
        return "overdue"
    if days_since_last_visit > average_interval_days:
        return "due"
    return "active"
