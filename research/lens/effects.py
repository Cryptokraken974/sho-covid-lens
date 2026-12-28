"""Exploratory inverse-variance synthesis of independent two-arm binary outcomes.

The caller establishes comparability and independence before supplying counts.
Ratios use the natural log scale for SE, weighting and heterogeneity. Differences
use events per 1,000 throughout. Tau² is in squared analysis units in both cases.
"""

from itertools import accumulate
from math import exp, fsum, log, sqrt
from statistics import NormalDist

_Z95 = NormalDist().inv_cdf(0.975)
_MAX_COUNT = 2**53 - 1  # Keep integer inputs exact across the JSON/JavaScript boundary.


def _trial(row, metric):
    a, n = row.get("treatment_events"), row.get("treatment_n")
    b, m = row.get("control_events"), row.get("control_n")
    if any(type(x) is not int or not 0 <= x <= _MAX_COUNT for x in (a, n, b, m)):
        raise ValueError("Both arms need exact, nonnegative integer counts and denominators.")
    if not n or not m or a > n or b > m:
        raise ValueError(
            "Each arm needs a positive denominator at least as large as its event count."
        )
    if a in (0, n) or b in (0, m):
        raise ValueError("An arm has zero events or all events. This analysis uses no correction.")

    if metric == "rr":
        # Katz log risk ratio and variance, expressed without subtracting nearly equal rates.
        return log((a * m) / (b * n)), (n - a) / (a * n) + (m - b) / (b * m)
    # Independent binomials with a separate estimated risk in each arm.
    difference = 1000 * (a * m - b * n) / (n * m)
    variance = 1_000_000 * (a * (n - a) / n**3 + b * (m - b) / m**3)
    return difference, variance


def _interval(theta, variance, metric):
    se = sqrt(variance)
    low, high = theta - _Z95 * se, theta + _Z95 * se
    if metric == "rr":
        theta, low, high = exp(theta), exp(low), exp(high)
    return {"estimate": theta, "low": low, "high": high, "se": se}


def _mean(values, weights):
    return fsum(x * w for x, w in zip(values, weights)) / fsum(weights)


def _heterogeneity(values, weights):
    """Cochran's Q, I² in percent and nonnegative DerSimonian–Laird tau²."""
    center = _mean(values, weights)
    q = fsum(w * (x - center) ** 2 for x, w in zip(values, weights))
    df = len(weights) - 1
    i2 = tau2 = 0.0
    if q > df:
        i2 = 100 * ((q - df) / q)
        # C = sum(w) - sum(w²)/sum(w). Pair products avoid cancellation
        # when one study supplies nearly all the precision.
        ordered = sorted(weights)
        previous = accumulate(ordered, initial=0.0)
        c = 2 * fsum(w * s for w, s in zip(ordered, previous)) / fsum(weights)
        tau2 = (q - df) / c
    return {"q": q, "df": df, "i2": i2, "tau2": tau2}


def summarize(rows, metric, model):
    """Return effects with 95% normal CIs, percentage weights and explicit omissions.

    Require unique IDs, metric 'rr' or 'rd' and model 'common' or 'random'.
    Estimate heterogeneity using common-effect weights in either model. Only
    random-effects weights include tau². Below two usable studies, omit the pool.
    """
    if metric not in ("rr", "rd") or model not in ("common", "random"):
        raise ValueError("Choose rr or rd and a common or random model.")
    studies = {}
    skipped = []
    seen = set()
    for row in rows:
        key = row.get("id") if isinstance(row, dict) else None
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError("Each trial requires a unique, nonempty ID.")
        seen.add(key)
        try:
            studies[key] = _trial(row, metric)
        except ValueError as exc:
            skipped.append({"id": key, "reason": str(exc)})

    values = [value for value, _ in studies.values()]
    weights = [1 / variance for _, variance in studies.values()]
    pooled = None
    if len(studies) >= 2:
        stats = _heterogeneity(values, weights)
        if model == "random":
            weights = [1 / (variance + stats["tau2"]) for _, variance in studies.values()]
        pooled = {**_interval(_mean(values, weights), 1 / fsum(weights), metric), **stats}

    total = fsum(weights)
    effects = [
        {"id": key, **_interval(value, variance, metric), "weight": 100 * (weight / total)}
        for (key, (value, variance)), weight in zip(studies.items(), weights)
    ]
    return {"effects": effects, "skipped": skipped, "pooled": pooled}
