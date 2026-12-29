"""Aggregate comparisons for the day-zero audit. No participant-level input."""

import math

Z = 1.959963984540054


def wilson(x, n):
    z2 = Z**2
    p = x / n
    center = (x + z2 / 2) / (n + z2)
    radius = Z * math.sqrt(n * p * (1 - p) + z2 / 4) / (n + z2)
    return max(0, center - radius), min(1, center + radius)


def estimate(events, people):
    """Crude risks, Newcombe hybrid score interval, approximate log RR interval."""
    if (
        len(people) != 2
        or len(events) != 2
        or not all(
            type(k) == int and type(n) == int and 0 <= k <= n and n > 0
            for k, n in zip(events, people)
        )
    ):
        raise ValueError("Expected counts of people by arm")
    x, y = events
    a, b = people
    p, q = x / a, y / b
    l1, u1 = wilson(x, a)
    l2, u2 = wilson(y, b)
    lo = p - q - math.hypot(p - l1, u2 - q)
    hi = p - q + math.hypot(q - l2, u1 - p)
    ratio = p / q if q else None
    low = high = None
    if 0 < x < a and 0 < y < b:
        half = Z * math.sqrt(1 / x - 1 / a + 1 / y - 1 / b)
        low = ratio * math.exp(-half)
        high = ratio * math.exp(half)
    return {
        "vaccine": p,
        "placebo": q,
        "difference": p - q,
        "difference_low": lo,
        "difference_high": hi,
        "rr": ratio,
        "rr_low": low,
        "rr_high": high,
        "efficacy": 1 - ratio if ratio is not None else None,
        "efficacy_low": 1 - high if high is not None else None,
        "efficacy_high": 1 - low if low is not None else None,
    }


def rate_ratio(deaths, days):
    """Equal-tailed exact interval, conditional on total deaths under Poisson rates."""
    a, b = deaths
    u, v = days
    if min(a, b, u, v) <= 0 or a + b > 200:
        raise ValueError("Check count and time data for two small mortality totals")
    n = a + b

    def quantile(k, alpha):
        left, right = 0.0, 1.0
        for _ in range(60):
            p = (left + right) / 2
            cdf = math.fsum(
                math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1)
            )
            if cdf > alpha:
                left = p
            else:
                right = p
        return p / (1 - p) * v / u

    return (a * v / (b * u), quantile(a - 1, 0.975), quantile(a, 0.025))
