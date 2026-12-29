"""Aggregate MI event rows for the two trials with blinded participant follow-up."""

import pandas as pd
from pandas.api.types import is_bool_dtype

WINDOWS = {"d0": 0, "d6": 6, "d13": 13, "d27": 27, "d55": 55, "blind": None}


def summarize(p, e):
    """p indexed by person, e has a row per dated MI. Return no identifiers.

    Time starts on the first injection date. Each person contributes at
    most one incident observation per cumulative analysis, and contributes
    observed calendar days through first MI or the blinded end, inclusive.
    """
    if not p.index.is_unique or p.index.hasnans or not e.id.isin(p.index).all():
        raise ValueError("Check population and event keys")
    for col in (p.vac, e.fatal, e.serious):
        if not is_bool_dtype(col) or col.isna().any():
            raise ValueError("Boolean flags required")
    for col in (p.stop, e.day, p.dose2.dropna()):
        if col.isna().any() or not col.mod(1).eq(0).all():
            raise ValueError("Integer days required")
    if p.stop.lt(0).any() or p.dose2.le(0).any() or e.term.isna().any():
        raise ValueError("Verify dates and coding")
    p = p[["vac", "stop", "dose2"]].copy()
    a = e[["id", "term", "day", "serious", "fatal"]].copy().reset_index(drop=True)
    a = a.join(p.rename(columns={"dose2": "second"}), on="id", validate="m:1")
    a = a[a.day.between(0, a.stop)].copy()
    a["after2"] = a.day.ge(a.second)
    first = a.groupby("id").day.min()

    def pair(z):
        return [int(z.vac.eq(v).sum()) for v in (True, False)]

    def people(z):
        return pair(z.drop_duplicates("id"))

    def metrics(z):
        return {
            "events": pair(z),
            "people": people(z),
            "serious": people(z[z.serious]),
            "fatal": people(z[z.fatal]),
            "serious_events": pair(z[z.serious]),
            "fatal_events": pair(z[z.fatal]),
        }

    windows = {}
    for key, day in WINDOWS.items():
        end = p.stop if day is None else p.stop.clip(upper=day)
        z = a if day is None else a[a.day.le(day)]
        days = pd.concat([end, first.reindex(p.index)], axis=1).min(axis=1) + 1
        windows[key] = {
            **metrics(z),
            "person_days": [int(days[p.vac.eq(v)].sum()) for v in (True, False)],
            "through": pair(p[p.stop.ge(day)]) if day is not None else None,
        }
    # Each record belongs to exactly one last-dose interval. People can recur.
    phase = {}
    for dose in [1, 2]:
        z = a[a.after2.eq(dose == 2)]
        elapsed = z.day if dose == 1 else z.day - z.second
        phase[str(dose)] = {"total": metrics(z)}
        for label, lo, hi in [
            ("d0", 0, 0),
            ("d1_6", 1, 6),
            ("d7_27", 7, 27),
            ("d28plus", 28, float("inf")),
        ]:
            phase[str(dose)][label] = metrics(z[elapsed.between(lo, hi)])
    return {
        "n": pair(p),
        "windows": windows,
        "terms": {str(term): metrics(z) for term, z in a.groupby("term")},
        "by_dose": phase,
        "second_doses": pair(p[p.dose2.le(p.stop)]),
    }
