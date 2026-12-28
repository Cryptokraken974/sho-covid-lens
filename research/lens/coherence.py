"""Reconstruct pooled totals, means and dispersion from alternative table partitions."""

from decimal import Decimal as D, localcontext
from itertools import combinations
import re
from . import candidates

_NUMBER = r"(?:[0-9]{1,10}(?:[·.][0-9]{1,6})?)"
_STATS = re.compile(rf"([-−]?{_NUMBER}) *(?:± *({_NUMBER})|\( *({_NUMBER}) *\))")
_MEAN_SD = re.compile(r"\bmean[s]? *(?:± *|\( *)?(?:sd\b|standard deviation)", re.I)
_SKIP = re.compile(
    r"\b(?:median|weighted|imputed|adjusted|estimated|modelled|modeled|log.transformed|geometric|interquartile|least.squares|standard error)\b",
    re.I,
)
_COUNT = re.compile(rf"({candidates._INTEGER}) *\( *{_NUMBER} *% *\)")
_DISCRETE = re.compile(
    r"\b(?:number of (?:visits|admissions|falls|doses|adverse events|hospitalizations|symptoms|episodes|children)|integer[- ](?:score|scale|rating)|whole[- ]number score)\b",
    re.I,
)


def interval(raw):
    value = D(raw.replace("·", ".").replace("−", "-"))
    half = D("0.5").scaleb(value.as_tuple().exponent)
    return value - half, value + half


def possible_total(n, raw):
    """Include both ties so an unknown tie policy does not create a flag."""
    low, high = interval(raw)
    return (n * low).to_integral_value(rounding="ROUND_CEILING") <= n * high


def pooled(groups):
    # For each possible partition use conservative outer bounds. Within-group
    # sums of squares allow both n and n-1 denominators. Between-group SS is
    # sum(i<j) n_i n_j (mean_i - mean_j)^2 / N.
    total = sum(n for n, _, _ in groups)
    means = tuple(sum(n * m[k] for n, m, _ in groups) / total for k in (0, 1))
    low = sum((n - 1) * max(D(0), s[0]) ** 2 for n, _, s in groups)
    high = sum(n * s[1] ** 2 for n, _, s in groups)
    for (n, a, _), (m, b, _) in combinations(groups, 2):
        low += n * m * max(D(0), a[0] - b[1], b[0] - a[1]) ** 2 / total
        high += n * m * max(abs(a[0] - b[1]), abs(b[0] - a[1])) ** 2 / total
    return means, ((low / total).sqrt(), (high / (total - 1)).sqrt())


def _entry(doc, table, i, j):
    return dict(
        id=doc["id"],
        revision=doc["revision"],
        locator=f"{table['label']} · row {i + 1}, column {j + 1}",
        text=table["rows"][i][j],
    )


def _partition(doc, table, results):
    rows = table["rows"]
    if not rows or _SKIP.search(table["caption"]):
        return None
    cols = []
    for j, header in enumerate(rows[0]):
        match = candidates._N.search(header)
        if match:
            n = candidates._integer(match[1])
            if not 1 <= n <= 100_000_000 or len(candidates._N_MARKER.findall(header)) != 1:
                return None
            cols.append((j, n))
    if not cols or len(cols) > 15 or cols[0][0] == 0:
        return None
    parsed = {}
    for i, row in enumerate(rows[1:], 1):
        if len(row) <= cols[-1][0]:
            continue
        label = " ".join(x for x in row[: cols[0][0]] if x).strip()
        if (
            not label
            or len(label) > 160
            or _SKIP.search(label)
            or candidates._N_MARKER.search(label)
        ):
            continue
        fields = [row[j] for j, n in cols]
        if any(len(x) > 96 for x in fields):
            continue
        stats = [_STATS.fullmatch(v) for v in fields]
        counts = [_COUNT.fullmatch(v) for v in fields]
        evidence = [_entry(doc, table, i, k) for k, x in enumerate(row[: cols[0][0]]) if x]
        for j, n in cols:
            evidence.extend([_entry(doc, table, 0, j), _entry(doc, table, i, j)])
        if all(counts):
            if any(candidates._integer(m[1]) > n for m, (_, n) in zip(counts, cols)):
                continue
            summary = {"count": sum(candidates._integer(m[1]) for m in counts)}
        elif all(stats) and (_MEAN_SD.search(table["caption"]) or _MEAN_SD.search(label)):
            if _DISCRETE.search(label):
                for match, (j, n) in zip(stats, cols):
                    results["checked"] += 1
                    if not possible_total(n, match[1]):
                        lo, hi = interval(match[1])
                        results["findings"].append(
                            dict(
                                rule="integer-mean",
                                state="review",
                                title="Integer mean needs verification",
                                summary=f"{label} · n = {n:,} and a mean of {match[1]} allow no whole-number total.",
                                detail=f"The rounding interval implies a total from {n * lo} to {n * hi}. Check that observations are integers, each person contributes once and the heading gives the actual denominator. Averaged items, missing values or weighting can explain a mismatch.",
                                evidence=evidence,
                            )
                        )
            if len(cols) < 2 or any(n < 2 for j, n in cols):
                continue
            means, sd = pooled(
                [(n, interval(m[1]), interval(m[2] or m[3])) for m, (_, n) in zip(stats, cols)]
            )
            summary = {"mean": means, "SD": sd}
        else:
            continue
        key = label.casefold()
        # A repeated label may denote a different subgroup, visit or endpoint.
        if key in parsed:
            parsed[key] = None
        else:
            parsed[key] = (label, summary, evidence)
    if len(cols) < 2:
        return None
    return sum(n for j, n in cols), parsed


def _format(span):
    if isinstance(span, int):
        return f"{span:,}"
    return " to ".join(format(x, ".7g") for x in span)


def _compare(left, right, results):
    total, a = left
    if total != right[0]:
        return
    b = right[1]
    overlap = [k for k in a if a[k] and b.get(k)]
    if len(overlap) < 2:
        return
    for key in overlap:
        label, values, ea = a[key]
        _, other, eb = b[key]
        for metric, x in values.items():
            if metric not in other:
                continue
            y = other[metric]
            results["checked"] += 1
            if x == y if metric == "count" else max(x[0], y[0]) <= min(x[1], y[1]) + D("1e-22"):
                continue
            assumption = "Check that the groups partition the same participants without missing values, overlapping arms, weights or differing time points."
            explanation = {
                "mean": "Reconstructed from the group sizes and the rounding interval of each mean.",
                "SD": "The pooled SD includes within-group and between-group variation, rounding and both SD denominator conventions.",
                "count": "The two sums use counts, independently of any printed percentages.",
            }[metric]
            results["findings"].append(
                dict(
                    rule="partition-" + metric.lower(),
                    state="review",
                    title=f"Different pooled {metric} · {label}",
                    summary=f"Both tables cover {total:,} by their headings. Reconstructed {metric} values are {_format(x)} versus {_format(y)}.",
                    detail=explanation + " " + assumption,
                    evidence=ea + eb,
                )
            )


def scan(docs):
    results = dict(checked=0, limited=False, findings=[])
    with localcontext() as ctx:
        ctx.prec = 55
        for doc in docs:
            tables = []
            for table in doc["tables"][:60]:
                row = _partition(doc, table, results)
                if row:
                    tables.append(row)
                if len(results["findings"]) >= 120:
                    break
            if len(doc["tables"]) > 60:
                results["limited"] = True
            for a, b in combinations(tables, 2):
                _compare(a, b, results)
                if len(results["findings"]) >= 120 or results["checked"] >= 50000:
                    break
            if len(results["findings"]) >= 120 or results["checked"] >= 50000:
                results["limited"] = True
                results["findings"] = results["findings"][:120]
                break
    return results
