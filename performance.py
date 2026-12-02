"""Account performance built from daily P&L and dated simulated cash flows."""
from datetime import date
from math import exp, expm1, fsum, isfinite, log


def annualized_irr(cashflows, start):
    """Find a unique annualized root in log-rate space using a 365-day year."""
    terms = [((day - start).days / 365, amount) for day, amount in sorted(cashflows.items()) if amount]
    if len(terms) < 2 or not any(value < 0 for _, value in terms) or not any(value > 0 for _, value in terms):
        return None
    if len(terms) == 2:
        (first_time, first), (last_time, last) = terms
        return as_rate(log(-last / first) / (last_time - first_time))

    def npv(log_rate):
        offset = max(-time * log_rate for time, _ in terms)
        return fsum(amount * exp(-time * log_rate - offset) for time, amount in terms)

    intervals = []
    left, low = -50.0, npv(-50.0)
    for step in range(1, 401):
        right = -50 + step / 4
        high = npv(right)
        if high == 0:
            intervals.append((right, right))
        elif low != 0 and (low > 0) != (high > 0):
            intervals.append((left, right))
        left, low = right, high
    if len(intervals) != 1:
        return None
    left, right = intervals[0]
    positive = npv(left) > 0
    for _ in range(70):
        middle = (left + right) / 2
        if (npv(middle) > 0) == positive:
            left = middle
        else:
            right = middle
    return as_rate((left + right) / 2)


def as_rate(log_rate):
    try:
        result = expm1(log_rate)
    except OverflowError:
        return None
    return result if isfinite(result) else None


def summarize(calendar, profile, today):
    start_key = profile.get("start")
    capital = profile.get("capital")
    flows = profile.get("flows", [])
    pnl_by_day = {day: pnl for day, pnl in calendar.items() if day >= (start_key or "")}
    ordered = sorted(pnl_by_day)
    running = 0.0
    series = []
    for key in ordered:
        running += pnl_by_day[key]
        series.append([key, round(running, 2)])
    result = {
        "start": start_key, "capital": capital, "flows": flows,
        "pnl": round(running, 2), "sessions": len(ordered), "pnl_series": series,
        "suggested_start": ordered[0] if ordered else today,
        "winning_days": sum(pnl > 0 for pnl in pnl_by_day.values()),
        "losing_days": sum(pnl < 0 for pnl in pnl_by_day.values()),
        "best": max(pnl_by_day.items(), key=lambda item: item[1], default=None),
        "equity": None, "funded": None, "equity_series": [],
        "return": None, "cagr": None, "xirr": None, "drawdown": None,
        "elapsed": 0, "nonpositive": False,
    }
    if capital is None:
        return result
    start, end = date.fromisoformat(start_key), date.fromisoformat(today)
    days = (end - start).days
    dated_flows = {}
    for item in flows:
        dated_flows[item["day"]] = dated_flows.get(item["day"], 0.0) + item["amount"]
    dates = sorted(set(ordered) | set(dated_flows) | {start_key})
    balance, growth, peak, drawdown = capital, 1.0, 1.0, 0.0
    equity_series = []
    valid_basis = True
    for key in dates:
        balance += dated_flows.get(key, 0.0)
        pnl = pnl_by_day.get(key, 0.0)
        next_balance = balance + pnl
        valid_basis = valid_basis and balance > 0 and next_balance > 0
        if valid_basis:
            growth *= next_balance / balance
            valid_basis = isfinite(growth) and growth > 0
            if valid_basis:
                peak = max(peak, growth)
                drawdown = min(drawdown, growth / peak - 1)
        balance = next_balance
        equity_series.append([key, round(balance, 2)])
    result.update(equity=round(balance, 2), funded=round(capital + sum(dated_flows.values()), 2),
                  elapsed=days, nonpositive=not valid_basis, equity_series=equity_series)
    if valid_basis:
        result.update({"return": growth - 1, "drawdown": drawdown})
    if days > 0 and valid_basis:
        result["cagr"] = as_rate(log(growth) * 365 / days)
    if days > 0 and balance > 0:
        cash = {date.fromisoformat(key): -amount for key, amount in dated_flows.items()}
        cash[start] = cash.get(start, 0.0) - capital
        cash[end] = cash.get(end, 0.0) + balance
        result["xirr"] = annualized_irr(cash, start)
    return result
