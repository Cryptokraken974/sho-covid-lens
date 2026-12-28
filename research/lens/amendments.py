"""Descriptive differences between two explicitly selected registration records."""

from collections import defaultdict
from datetime import date
import re


def posted(protocol, field):
    stamp = protocol.get("statusModule", {}).get(field, {})
    value = stamp.get("date", "")
    if stamp.get("type", "ACTUAL") != "ACTUAL" or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
    ):
        return ""
    try:
        date.fromisoformat(value)
        return value
    except ValueError:
        return ""


def outcomes(protocol):
    items = []
    for group in ("primary", "secondary", "other"):
        field = group + "Outcomes"
        for i, row in enumerate(protocol.get("outcomesModule", {}).get(field, [])):
            items.append(
                {
                    "role": group,
                    "measure": row.get("measure", ""),
                    "time": row.get("timeFrame", ""),
                    "description": row.get("description", ""),
                    "locator": f"protocolSection.outcomesModule.{field}[{i}]",
                }
            )
    return items


def _normal(text):
    return " ".join(text.casefold().split())


def _diff(old, new):
    a = outcomes(old)
    b = outcomes(new)

    def change(field, x, y):
        return {"field": field, "before": x, "after": y}

    # Cancel exact duplicates as a multiset before looking for unique moves.
    def signature(row):
        return tuple(_normal(row[k]) for k in ("measure", "time", "role", "description"))

    right = defaultdict(list)
    for row in b:
        right[signature(row)].append(row)
    retained = []
    for row in a:
        matches = right[signature(row)]
        if matches:
            matches.pop()
        else:
            retained.append(row)
    a = retained
    b = [row for matches in right.values() for row in matches]
    # Avoid manufacturing switches when the same measure exists at several timepoints.
    for fields in (("measure", "time", "role"), ("measure", "time"), ("measure",)):

        def group(items):
            result = defaultdict(list)
            for item in items:
                if item["measure"].strip():
                    result[tuple(_normal(item[k]) for k in fields)].append(item)
            return result

        left, right = group(a), group(b)
        for key, rows in left.items():
            if len(rows) != 1 or len(right[key]) != 1:
                continue
            x, y = rows[0], right[key][0]
            a.remove(x)
            b.remove(y)
            labels = [
                label
                for field, label in (
                    ("role", "Role"),
                    ("time", "Time frame"),
                    ("description", "Description"),
                )
                if _normal(x[field]) != _normal(y[field])
            ]
            if labels:
                yield change(" + ".join(labels), x, y)
    for item in a:
        yield change("Only in earlier record", item, None)
    for item in b:
        yield change("Only in selected record", None, item)


def changes(old, new):
    fields = list(_diff(old, new))

    def mask(p):
        info = p.get("designModule", {}).get("designInfo", {}).get("maskingInfo", {})
        return [
            info.get("masking", ""),
            *sorted(info.get("whoMasked", [])),
            info.get("maskingDescription", ""),
        ]

    def eligibility(p):
        return [p.get("eligibilityModule", {}).get("eligibilityCriteria", "")]

    for field, selector, path in (
        ("Masking", mask, "designModule.designInfo.maskingInfo"),
        ("Eligibility", eligibility, "eligibilityModule.eligibilityCriteria"),
    ):

        def entry(p):
            return {
                "role": "",
                "time": "",
                "measure": field,
                "description": " · ".join(filter(None, selector(p))),
                "locator": "protocolSection." + path,
            }

        x, y = entry(old), entry(new)
        if _normal(x["description"]) != _normal(y["description"]):
            fields.append({"field": field, "before": x, "after": y})
    return fields
