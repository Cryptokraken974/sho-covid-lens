"""Small, deterministic checks. No access to case labels, study names or reviewer prose."""
from decimal import Decimal, ROUND_HALF_UP

VERSION = "0.1.0"
TARGET = "hcq-mortality"
ARMS = ("treatment", "control")
METHODS = {
    "CORRECTION": ("Published correction", "Compare analyzed totals across linked versions and require a correction notice. A change in the sample alone cannot establish a change in treatment effect."),
    "FOLLOW_UP": ("Follow-up and data cutoffs", "Check whether event counts changed across different cutoffs for the same comparison. Examine completeness and censoring before inferring why."),
    "DENOMINATOR": ("Analysis denominators", "Compare the number randomized with the number assessed in each arm. Check exclusions, missing outcomes and the planned analysis population."),
    "ELIGIBILITY": ("Question eligibility", "Compare the assigned question with the target of 28-day mortality in hospitalized patients on hydroxychloroquine versus control. A match still requires a design review before pooling."),
    "RETRACTION": ("Retraction status", "Check the report status and its linked notice. Keep the publication history visible and exclude retracted reports from current primary synthesis."),
    "PERCENTAGE": ("Reported percentages", "Divide each event count by its analyzed denominator and round the percentage to one decimal, with halves rounded up. Only unadjusted proportions are eligible."),
}


def percentages(result):
    checks = []
    for arm in ARMS:
        events, n, reported = (result[f"{arm}_{key}"] for key in ("events", "n", "pct"))
        computed = None
        if events is not None and n:
            computed = (Decimal(events * 100) / Decimal(n)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        state = "unassessed"
        if reported is not None and computed is not None:
            state = "matched" if computed == Decimal(str(reported)) else "review"
        checks.append({"arm": arm, "computed": float(computed) if computed is not None else None, "state": state})
    return checks


def evaluate(rule, claim_id, docs, results):
    """The benchmark has one outcome per comparison and at most one result per version."""
    if rule == "ELIGIBILITY":
        return "clear" if claim_id == TARGET else "outside_scope"
    reports = {d["id"]: d for d in docs if d["role"] == "report"}
    notices = {(d["kind"], d["notice_for_id"]) for d in docs if d["role"] == "notice"}
    if rule == "RETRACTION":
        if len(reports) == 1 and any(
            d["status"] == "retracted" and ("retraction", d["id"]) in notices
            for d in reports.values()
        ):
            return "excluded"
        return "unassessed"
    if rule == "DENOMINATOR":
        if len(results) != 1 or any(results[0][f"randomized_{a}_n"] is None for a in ARMS):
            return "unassessed"
        r = results[0]
        return "review" if any(r[f"randomized_{a}_n"] != r[f"{a}_n"] for a in ARMS) else "clear"
    if rule not in {"CORRECTION", "FOLLOW_UP"}:
        raise ValueError(f"Unknown rule {rule}")
    if len(results) != 2:
        return "unassessed"
    old, new = results
    after = reports.get(new["document_id"])
    if old["document_id"] not in reports or not after or after["supersedes_id"] != old["document_id"]:
        return "unassessed"
    if rule == "CORRECTION":
        if ("correction", old["document_id"]) not in notices or after["status"] != "corrected":
            return "unassessed"
        def size(r):
            return r["treatment_n"] + r["control_n"]
        return "corrected" if size(new) != size(old) else "clear"
    if not old["cutoff"] or not new["cutoff"] or old["cutoff"] >= new["cutoff"]:
        return "unassessed"
    if any(r[f"{a}_events"] is None for r in results for a in ARMS):
        return "unassessed"
    return "review" if any(old[f"{a}_events"] != new[f"{a}_events"] for a in ARMS) else "clear"
