"""Screen explicitly labelled table cells for internal numerical consistency."""

from decimal import Decimal
import re


_QUALIFIER = r"(?:adjusted|unadjusted|(?:two|one)[ ‐‑–-]sided)"
_P_HEADER = re.compile(
    rf"(?:{_QUALIFIER} )?p(?:[ ‐‑–-]?value)?(?: \({_QUALIFIER}\))?",
    re.I,
)
_CI_HEADER = re.compile(r"\b(?:CI|confidence intervals?)\b", re.I)
_LEVEL = re.compile(r"\b[0-9]{1,2}(?:\.[0-9]+)?\s*%")
_MARK = re.compile(r"\s*(?:\[[a-zA-Z0-9*†‡§¶‖]{1,4}\]|\^\([a-zA-Z*†‡§¶‖]\)|[*†‡§¶‖]+)$")
_NUMBER = r"[+-]?(?:[0-9]{1,18}(?:\.[0-9]{1,18})?|\.[0-9]{1,18})(?:[Ee][+-]?[0-9]{1,3})?"
_P_VALUE = re.compile(rf"(?:[pP]\s*)?(<=|>=|[<>≤≥=])?\s*({_NUMBER})")
_INTERVAL = re.compile(
    rf"({_NUMBER})\s*([\[(])\s*({_NUMBER})\s*(?:–|—|-|to|,(?=\s|[+-]?[0-9]*\.))\s*({_NUMBER})\s*([\])])",
    re.I,
)


def _clean(text):
    return _MARK.sub("", text.strip()).replace("·", ".").replace("−", "-")


def _p_value(value):
    match = _P_VALUE.fullmatch(value)
    if not match:
        return "unassessed", None, "A single numeric p-value or threshold is needed."
    op, number = match.groups()
    bound = Decimal(number)
    domain = "0 ≤ p ≤ 1"
    if op in ("<", "<=", "≤"):
        impossible = bound < 0 or (bound == 0 and op == "<")
    elif op in (">", ">=", "≥"):
        impossible = bound > 1 or (bound == 1 and op == ">")
    else:
        impossible = not 0 <= bound <= 1

    if impossible:
        return "review", domain, "No valid p-value fits this report. Verify the sign and precision."
    if not 0 <= bound <= 1:
        return "unassessed", domain, "This threshold leaves the whole probability range possible."
    if bound == 0 and op not in (">", ">=", "≥"):
        return "unassessed", domain, "The displayed zero may reflect rounding. Check the precision."
    return "matched", domain, "Compatible with the probability range. The test was not rerun."


def _interval(value):
    match = _INTERVAL.fullmatch(value)
    if not match or match[2] + match[5] not in ("()", "[]"):
        return "unassessed", None, "Expected one estimate with two confidence limits in this cell."
    estimate, _, lower, upper, _ = match.groups()
    point, low, high = map(Decimal, (estimate, lower, upper))
    left = "≤" if low <= point else ">"
    right = "≤" if point <= high else ">"
    comparison = f"{lower} {left} {estimate} {right} {upper}"
    if low > high:
        return "review", comparison, "The lower limit exceeds the upper limit. Verify their order."
    if point < low or point > high:
        return (
            "review",
            comparison,
            "The estimate is outside the interval. Check the interval method, scale and rounding.",
        )
    return (
        "matched",
        comparison,
        "The limits bracket the estimate. Interval width was not recalculated.",
    )


def checks(table: dict):
    """Use one-based addresses. Blank cells may be merged placeholders, so omit them."""
    rows = table["rows"]
    headers = {}
    for r, row in enumerate(rows[:3], 1):
        # "P value | 0.2 | 0.3" labels a row, not all subsequent cells in column one.
        has_values = any(len(t) <= 160 and _P_VALUE.fullmatch(_clean(t)) for t in row[1:] if t)
        for c, text in enumerate(row, 1):
            if not text or len(text) > 160 or (c == 1 and has_values):
                continue
            label = _clean(text)
            if _P_HEADER.fullmatch(label):
                headers[c] = r, text, "p_value"
            # A data cell may also contain "95% CI" alongside the estimate or limits.
            elif _CI_HEADER.search(label) and not re.search(r"\d", _LEVEL.sub("", label)):
                headers[c] = r, text, "interval"
    if not headers:
        return
    for r, row in enumerate(rows, 1):
        for c, text in enumerate(row, 1):
            if c not in headers or not text.strip():
                continue
            header_row, header, rule = headers[c]
            if r <= header_row:
                continue
            value = _clean(text) if len(text) <= 160 else ""
            if value.lower() in {"-", "–", "—", "n/a", "na", "nr", "..", "…"}:
                state, computed, reason = "unassessed", None, "No numeric value was reported here."
                value = None
            else:
                state, computed, reason = (_p_value if rule == "p_value" else _interval)(value)
            label = next(
                (t for i, t in enumerate(row[: c - 1], 1) if i not in headers and t.strip()),
                f"Row {r}",
            )
            yield {
                "row": r,
                "column": c,
                "row_label": label[:240],
                "column_label": header,
                "context": [[header_row, c]],
                "rule": rule,
                "reported": value or None,
                "computed": computed,
                "state": state,
                "reason": reason,
            }
