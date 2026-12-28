"""Reconstruct the dated record for a COVID Lens question and store retrospective appraisals."""

import argparse
import json
import sqlite3
import sys

from . import archive, chronology as time, synthesis
from .synthesis import digest, now

FIELDS = {
    "institution": 90,
    "date": 10,
    "kind": 20,
    "title": 130,
    "summary": 1200,
    "scope": 600,
    "url": 1000,
    "locator": 350,
}
KINDS = {"statement", "trial", "recommendation", "regulatory"}
JUDGMENTS = {"supports", "challenges", "mixed", "insufficient", "different_scope"}
LEVELS = {"high", "moderate", "low", "very_low", "unassessed"}


def _fields(data, limits, others):
    if not isinstance(data, dict) or data.keys() != limits.keys() | others:
        raise ValueError("Check the required fields for this record.")
    clean = data.copy()
    for key, limit in limits.items():
        value = data[key]
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or "\0" in value:
            raise ValueError(f"Provide {key} in 1 to {limit} characters.")
        clean[key] = value.strip()
    if "date" in limits:
        time.day(clean["date"])
    if "url" in limits:
        time.url(clean["url"])
    if "confirmed" in others and clean.pop("confirmed") is not True:
        raise ValueError("Review and confirm the public source.")
    return clean


def _ids(values, allowed):
    if (
        not isinstance(values, list)
        or len(values) > 100
        or any(not isinstance(x, str) or x not in allowed for x in values)
        or len(values) != len(set(values))
    ):
        raise ValueError("Select distinct, available sources or questions.")
    return sorted(values)


def _statement(data, claims, curated=False):
    if curated:
        item = _fields(data, FIELDS, {"claims", "previous", "id", "series"})
        item["reviewer"] = None
        if not all(time.KEY.fullmatch(item[k]) for k in ("id", "series")):
            raise ValueError("Check statement identifiers.")
    else:
        item = _fields(data, dict(FIELDS, reviewer=90), {"claims", "previous", "confirmed"})
    if item["kind"] not in KINDS or not item["claims"]:
        raise ValueError("Choose a statement type and linked question.")
    item["claims"] = _ids(item["claims"], claims)
    return item


def _attach(item, items):
    prev = item["previous"]
    if prev is None:
        series = item.get("series", item["id"])
        if any(s["series"] == series for s in items.values()):
            raise ValueError("A series needs a single starting statement.")
    else:
        if (
            not isinstance(prev, str)
            or prev not in items
            or any(s["previous"] == prev for s in items.values())
        ):
            raise ValueError("Choose the latest earlier statement in this series.")
        earlier = items[prev]
        series = earlier["series"]
        if (
            earlier["date"] >= item["date"]
            or earlier["institution"] != item["institution"]
            or not set(item["claims"]).intersection(earlier["claims"])
        ):
            raise ValueError("Use a later date, the same institution and a shared question.")
    if item.get("series", series) != series or item["id"] in items:
        raise ValueError("Check the statement series or repeated identifier.")
    items[item["id"]] = dict(item, series=series)


def _statements(db, claims):
    items = {}
    for entry in sorted(time.read("statements"), key=lambda e: (e["date"], e["id"])):
        _attach(_statement(entry, claims, True), items)
    for row in db.execute("SELECT * FROM timeline_statements ORDER BY rowid"):
        data = json.loads(row["record"])
        if row["id"] != "local-" + digest(data):
            raise ValueError("The saved statement failed its integrity check.")
        _attach(dict(data, id=row["id"]), items)
    return items


def _add(db, claim, claims, items, value):
    item = _statement(value, claims)
    if claim not in item["claims"]:
        raise ValueError("Include the selected question.")
    key = "local-" + digest(item)
    if key not in items:
        _attach(dict(item, id=key), items)
        db.execute(
            "INSERT INTO timeline_statements VALUES(?,?,?)", (key, now(), archive.encode(item))
        )
    return dict(id=key, date=item["date"])


def _date(db, claim, undated, value):
    proof = _fields(
        value,
        dict(reviewer=90, date=10, url=1000, locator=350, source=100, fingerprint=64),
        {"confirmed"},
    )
    if not any(
        d["id"] == proof["source"] and d["can_date"] and d["fingerprint"] == proof["fingerprint"]
        for d in undated
    ):
        raise ValueError("Check that this edition is unchanged and still needs a date.")
    proof["claim"] = claim
    db.execute(
        "INSERT INTO timeline_dates VALUES (?,?,?,?,?)",
        (claim, proof["source"], now(), digest(proof), archive.encode(proof)),
    )
    return dict(id=proof["source"], date=proof["date"])


def _appraise(db, report, uid, key, value):
    if key not in {s["id"] for s in report["statements"]}:
        raise ValueError("Choose a statement public by the selected date.")
    item = _fields(
        value, dict(reviewer=90, reason=1400, counterpoint=1000, fit=20, strength=20), {"sources"}
    )
    eligible = set(report["active"]) | {
        r["id"] for r in report["records"] if r["kind"] not in time.PAPERS
    }
    item["sources"] = _ids(item["sources"], eligible)
    if (
        item["fit"] not in JUDGMENTS
        or item["strength"] not in LEVELS
        or (not item["sources"] and item["fit"] in {"supports", "challenges", "mixed"})
        or (not eligible and item["strength"] != "unassessed")
    ):
        raise ValueError("Check evidence fit, strength and supporting sources at the cutoff.")
    db.execute(
        "INSERT INTO timeline_appraisals (uid,statement,created,record) VALUES(?,?,?,?)",
        (uid, key, now(), archive.encode(item)),
    )


def _saved(db, claim, uid):
    row = db.execute(
        "SELECT * FROM timeline_snapshots WHERE uid=? AND claim=?", (uid, claim)
    ).fetchone()
    if not row:
        raise ValueError("No matching saved snapshot.")
    report = json.loads(row["report"])
    if digest(report) != uid or report["claim"]["id"] != claim or report["as_of"] != row["as_of"]:
        raise ValueError("The saved snapshot failed its integrity check.")
    return report


def _history(db, claim):
    entries = {}
    for row in db.execute(
        """SELECT a.* FROM timeline_appraisals a JOIN timeline_snapshots s
        ON a.uid=s.uid WHERE s.claim=? ORDER BY a.id DESC""",
        (claim,),
    ):
        entries.setdefault(row["uid"], []).append(
            dict(
                json.loads(row["record"]),
                **{k: row[k] for k in ("id", "statement", "uid", "created")},
            )
        )
    return [
        dict(row, appraisals=entries.get(row["uid"], []))
        for row in db.execute(
            """SELECT uid,as_of,saved FROM timeline_snapshots
            WHERE claim=? ORDER BY as_of DESC,saved DESC,uid""",
            (claim,),
        )
    ]


def dispatch(request):
    if not isinstance(request, dict) or request.get("action") not in (
        "view",
        "add",
        "date",
        "save",
        "appraise",
        "download",
    ):
        raise ValueError("Unknown timeline operation.")
    action = request["action"]
    claim = request.get("claim", synthesis.DEFAULT)
    uid = request.get("uid")
    if uid is not None and (
        not isinstance(uid, str)
        or not synthesis.HASH.fullmatch(uid)
        or action not in ("view", "download")
        or request.get("as_of") is not None
    ):
        raise ValueError("Choose a saved snapshot or a date.")
    with archive.connection() as db:
        db.execute("BEGIN" if action in ("view", "download") else "BEGIN IMMEDIATE")
        stored = _saved(db, claim, uid) if uid is not None else None
        if action == "download":
            if stored is None:
                raise ValueError("Save a snapshot first.")
            appraisals = next(item for item in _history(db, claim) if item["uid"] == uid)[
                "appraisals"
            ]
            return {"payload": archive.encode(dict(report=stored, uid=uid, appraisals=appraisals))}
        datasets = synthesis.catalog(db)
        if claim not in datasets:
            raise ValueError("Unknown question.")
        statements = _statements(db, datasets)
        if action == "add":
            return _add(db, claim, datasets, statements, request["statement"])
        records, undated = time.documents(datasets[claim], db)
        if action == "date":
            return _date(db, claim, undated, request["publication"])
        items = sorted(statements.values(), key=lambda s: (s["date"], s["id"]))
        as_of = stored["as_of"] if stored else request.get("as_of")
        if as_of is None and action == "view":
            as_of = max(
                [r["date"] for r in records] + [s["date"] for s in items if claim in s["claims"]],
                default=time.today(),
            )
        current = time.project(time.brief(datasets[claim]), as_of, records, items)
        basis = digest(current)
        if action in ("save", "appraise"):
            if request.get("basis") != basis:
                raise ValueError(
                    "The evidence at this date changed. Reopen this date before saving."
                )
            db.execute(
                "INSERT INTO timeline_snapshots VALUES(?,?,?,?,?) ON CONFLICT(uid) DO NOTHING",
                (basis, claim, as_of, now(), archive.encode(current)),
            )
            if action == "appraise":
                _appraise(db, current, basis, request["statement"], request["appraisal"])
        history = _history(db, claim)
        key = uid or basis
        saved = next((h for h in history if h["uid"] == key), None)
        if saved and stored is None:
            _saved(db, claim, key)
        return dict(
            report=stored or current,
            uid=key,
            saved=bool(saved),
            stale=key != basis,
            appraisals=saved["appraisals"] if saved else [],
            history=history,
            today=time.today(),
            claims=[time.brief(ds) for ds in datasets.values()],
            all_statements=items,
            later=[r for r in records if r["date"] > as_of],
            undated=undated,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    cmd.add_parser("bridge")
    for action in ("view", "save"):
        arg = cmd.add_parser(action)
        arg.add_argument("claim", nargs="?", default=synthesis.DEFAULT)
        group = arg.add_mutually_exclusive_group()
        group.add_argument("--as-of")
        if action == "view":
            group.add_argument("--uid")
    args = parser.parse_args()
    try:
        if args.action == "bridge":
            request = json.load(sys.stdin)
        else:
            request = dict(vars(args), action="view")
            if args.action == "save":
                initial = dispatch(request)
                request.update(
                    action="save", basis=initial["uid"], as_of=initial["report"]["as_of"]
                )
        print(archive.encode(dispatch(request)))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as e:
        print(
            archive.encode(
                dict(
                    error=str(e)
                    if isinstance(e, ValueError)
                    else "Check timeline inputs and the local archive."
                )
            )
        )
        return int(args.action != "bridge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
