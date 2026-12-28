"""Version-pinned checks over extracted article tables. No provider requests."""

import argparse
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
from hashlib import sha256
from itertools import chain
import json
import re
import sqlite3
import sys

from . import archive, bounds, pubbug
from .candidates import candidates
from .corpus import KEY
from .extract import extract_jats

VERSION = "1.0.0"
MAX_CHECKS = 2_000
MAX_REPORT = 16 * 1024 * 1024


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def percentage(candidate):
    """Preserve reported precision. Never substitute a randomized total for a missing base."""
    n, d, reported = (candidate[k] for k in ("numerator", "denominator", "reported"))
    check = dict(candidate, rule="percentage", state="unassessed", computed=None, proof=None)
    if candidate["reason"]:
        return check
    if n is None or d is None or reported is None or d <= 0:
        check["reason"] = "A count, a positive denominator and a reported percentage are required."
        return check
    if not 0 <= n <= d or not 0 <= Decimal(reported) <= 100:
        check.update(
            state="review",
            reason="Outside the range of a crude proportion. Check for repeated events, units or an incorrect denominator.",
        )
        return check

    # Bounded 12-digit inputs and at most six fractional places from candidates().
    with localcontext() as ctx:
        ctx.prec = 40
        value = Decimal(100 * n) / d
        target = Decimal(reported)
        places = target.as_tuple().exponent
        unit = Decimal(1).scaleb(places)
        computed = value.quantize(unit, rounding=ROUND_HALF_UP)
        ties = abs(value - target) == unit / 2
        intermediate = value.quantize(unit / 10, rounding=ROUND_HALF_UP)
        twice = intermediate.quantize(unit, rounding=ROUND_HALF_UP)
    basis = {
        "column": "Uses the group size in the column heading. Check for exclusions or missing data.",
        "row": "Uses the group size in the row label. Check for exclusions or missing data.",
        "inline": "Uses the denominator printed in this cell.",
        "adjacent": "Uses the fraction printed next to this percentage.",
    }[candidate["basis"]]
    if computed == target:
        reason = "The crude percentage agrees at the reported precision."
    elif ties:
        reason = "Exactly halfway between two rounded values. A different rounding convention could explain the difference."
    elif twice == target:
        reason = (
            f"Rounding first to {intermediate}% and then to {reported}% would reproduce the reported number. "
            "Double rounding is a possible explanation. Verify the original calculation."
        )
    else:
        reason = "The crude percentage differs. Verify the analysis population, footnotes and original cell before drawing a conclusion."
    check.update(
        computed=format(computed, "f"),
        state="matched" if computed == target else "review",
        reason=reason + " " + basis,
        proof={"method": "percent", "inputs": [n, d], "reported": reported, "operator": "="},
    )
    return check


def _evidence(table, index, check):
    row, col = check["row"], check["column"]

    def cell(r, c):
        return table["rows"][r - 1][c - 1]

    result = dict(numerator=None, denominator=None, basis=None, proof=None, pubbug=None)
    result.update(check)
    result.update(
        table=index,
        raw=cell(row, col),
        context=[{"row": r, "column": c, "text": cell(r, c)} for r, c in check["context"]],
    )
    return result


def _cross_check(checks):
    pending = [c for c in checks if c["proof"]]
    if not pending:
        return
    results = pubbug.replay([c["proof"] for c in pending])
    for c, result in zip(pending, results, strict=True):
        c["pubbug"] = result
        if result["inconclusive"] or result["error"]:
            continue
        if result["mismatch"] and c["state"] == "matched":
            c["state"] = "review"
            c["reason"] += (
                " PubBug flagged this calculation. Inspect both methods and their precision."
            )


def evaluate(doc):
    checks = []
    limited = False
    tables = []
    for index, table in enumerate(doc["tables"], 1):
        tables.append({k: table[k] for k in ("label", "locator", "caption")})
        if limited:
            continue
        found = chain(map(percentage, candidates(table)), bounds.checks(table))
        for check in found:
            if len(checks) >= MAX_CHECKS:
                limited = True
                break
            checks.append(_evidence(table, index, check))
    _cross_check(checks)
    checks.sort(key=lambda c: (c["table"], c["row"], c["column"], c["rule"]))
    return tables, checks, limited


def _run(doc):
    if not doc["tables"] or doc["coverage"] != "full_text":
        raise ValueError("This version has no extracted article tables. No checks were run.")
    if not any(a["kind"] == "article" for a in doc["assets"]):
        raise ValueError("The original article file is missing.")
    for asset in doc["assets"]:
        raw = archive.raw_object(doc["id"], doc["revision"], asset["kind"])
        if asset["kind"] == "article" and extract_jats(raw)["tables"] != doc["tables"]:
            raise ValueError(
                "The stored tables could not be reproduced from the article XML. Check the extraction version."
            )
    tables, checks, limited = evaluate(doc)
    proofs = [c["pubbug"] for c in checks if c["pubbug"] is not None]
    summary = {
        "id": doc["id"],
        "revision": doc["revision"],
        "version": VERSION,
        "created": datetime.now(timezone.utc).isoformat(timespec="microseconds"),
        "pubbug_revision": pubbug.REVISION,
        "replays": len(proofs),
        "inconclusive": sum(bool(p["inconclusive"] or p["error"]) for p in proofs),
        "limited": limited,
        **{
            state: sum(c["state"] == state for c in checks)
            for state in ("review", "matched", "unassessed")
        },
    }
    source = next(s for s in doc["history"] if s["revision"] == doc["revision"])
    report = {
        "schema": "covid-lens/numerical-v1",
        "summary": summary,
        "pubbug_sha256": pubbug.SOURCE_SHA256,
        "source": source,
        "assets": doc["assets"],
        "extractor": doc["extractor"],
        "warnings": doc["warnings"],
        "tables": tables,
        "checks": checks,
    }
    payload = archive.encode(report)
    if len(payload.encode()) > MAX_REPORT:
        raise ValueError("The audit exceeds the 16 MiB report limit. No partial run was saved.")
    uid = digest(payload)
    with archive.connection() as db:
        db.execute(
            "INSERT INTO numerical_runs VALUES (?,?,?,?,?,?)",
            (uid, doc["id"], doc["revision"], summary["created"], archive.encode(summary), payload),
        )
    return uid


def index():
    # A previous edition's run must never be shown as coverage of the latest one.
    items = archive.listing()
    with archive.connection() as db:
        rows = db.execute("""SELECT key,revision,summary,uid FROM (
            SELECT key,revision,summary,uid,
            row_number() OVER (PARTITION BY key,revision ORDER BY created DESC,uid DESC) rank
            FROM numerical_runs) WHERE rank=1""")
        latest = {(r["key"], r["revision"]): r for r in rows}
        for item in items:
            row = latest.get((item["id"], item["revision"]))
            item["audit"] = dict(json.loads(row["summary"]), uid=row["uid"]) if row else None
    return {"items": items, "version": VERSION}


def view(key, revision, uid=None, run=False):
    doc = archive.detail(key, revision)
    if run:
        uid = _run(doc)
    with archive.connection() as db:
        rows = db.execute(
            """SELECT uid,summary FROM numerical_runs WHERE key=?
                          ORDER BY created DESC,uid DESC""",
            (key,),
        )
        history = [dict(json.loads(row["summary"]), uid=row["uid"]) for row in rows]
        if uid is None:
            uid = next((h["uid"] for h in history if h["revision"] == revision), None)
        report = None
        if uid:
            row = db.execute(
                """SELECT report FROM numerical_runs
                              WHERE uid=? AND key=? AND revision=?""",
                (uid, key, revision),
            ).fetchone()
            if not row:
                raise ValueError("No matching audit for this source version.")
            if digest(row["report"]) != uid:
                raise ValueError("The saved audit failed its integrity check.")
            report = json.loads(row["report"])
    return {
        "uid": uid,
        "report": report,
        "history": history,
        "source": next(s for s in doc["history"] if s["revision"] == revision),
        "latest": doc["history"][0],
    }


def dispatch(request):
    if not isinstance(request, dict):
        raise ValueError("Invalid request.")
    action = request.get("action")
    if action == "index":
        return index()
    key, rev, uid = (request.get(k) for k in ("id", "revision", "uid"))
    if (
        not isinstance(key, str)
        or not KEY.fullmatch(key)
        or type(rev) is not int
        or not 1 <= rev <= 2147483647
    ):
        raise ValueError("Supply the saved source ID and a positive revision.")
    if uid is not None and (not isinstance(uid, str) or not re.fullmatch("[0-9a-f]{64}", uid)):
        raise ValueError("Invalid audit ID.")
    if action == "view" or (action == "run" and uid is None):
        return view(key, rev, uid, run=action == "run")
    raise ValueError("Invalid audit action.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("bridge", help="Handle a local JSON command")
    commands.add_parser("index", help="List current versions and their latest checks")
    for action in ("view", "run"):
        cmd = commands.add_parser(action)
        cmd.add_argument("id", nargs="?" if action == "run" else None)
        cmd.add_argument("--revision", type=int)
        if action == "run":
            cmd.add_argument(
                "--all", action="store_true", help="Audit latest versions with extracted tables"
            )
        else:
            cmd.add_argument("--uid")
    args = parser.parse_args()
    try:
        if args.action == "bridge":
            result = dispatch(json.load(sys.stdin))
        elif args.action == "index":
            result = index()
        elif args.action == "run" and args.all:
            if args.id or args.revision is not None:
                parser.error("--all cannot be combined with a source ID or revision")
            failed = False
            for source in archive.listing():
                if not source["table_count"]:
                    print(source["id"], "skipped · no extracted tables")
                    continue
                try:
                    detail = view(source["id"], source["revision"], run=True)
                    print(source["id"], detail["uid"], archive.encode(detail["report"]["summary"]))
                except ValueError as exc:
                    print(source["id"], str(exc), file=sys.stderr)
                    failed = True
            return int(failed)
        else:
            if not args.id:
                parser.error("Provide a source ID or --all")
            if args.revision is None:
                args.revision = archive.detail(args.id)["revision"]
            result = dispatch(vars(args))
        print(archive.encode(result))
    except (ValueError, sqlite3.Error, OSError) as exc:
        message = (
            str(exc) if isinstance(exc, ValueError) else "The local audit store is unavailable."
        )
        print(archive.encode({"error": message}))
        return int(args.action != "bridge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
