"""Evidence-backed trial integrity screening on pinned registry, publication and plan editions."""

import argparse
import json
import re
import sqlite3
import sys
from . import allocation, archive, audit, blinding, integrity_ai, methods, plan_evidence, protocol
from .synthesis import digest, now

VERSION = "1.0.0"


def _dates(source):
    start = source["started"]
    posted = source["first_posted"]
    present = source["selected"]["posted"]
    citation = source["paper"]["published"]
    observed = bool(posted and start)
    state = "review" if observed and posted > start else "documented" if observed else "unclear"
    message = (
        "The first public registration follows the recorded study start."
        if state == "review"
        else "The registration was public by the recorded start date."
        if observed
        else "Both actual dates are needed to compare registration and study start."
    )
    dates = [
        methods._field("protocolSection.statusModule." + key + ".date", v)
        for key, v in (
            ("studyFirstPostDateStruct", posted),
            ("startDateStruct", start),
            ("lastUpdatePostDateStruct", present),
        )
    ]
    detail = "Check first enrollment, submission, review delays and earlier records. Posting dates alone cannot date a protocol decision."
    if present and re.fullmatch(r"\d{4}-\d\d-\d\d", citation) and present > citation:
        detail += " This registry edition was posted after the indexed paper date. Seek an earlier version."
    check = methods._check("registration", "Registration timing", state, message, detail, dates, [])
    return dict(check, code="registration", role="")


def _source(pmid, nct, comparison=None):
    if comparison:
        with archive.connection() as db:
            return protocol._saved(db, pmid, nct, comparison)
    trial = archive.detail(nct)
    return protocol.build(
        pmid,
        nct,
        archive.detail(pmid)["revision"],
        trial["revision"],
        "v" + str(trial["revision"]),
        "",
    )


def _numbers(source):
    p = source["paper"]
    if not p["table_count"]:
        return None
    data = audit.view(p["id"], p["revision"])
    return dict(data["report"]["summary"], uid=data["uid"]) if data["report"] else None


def build(source, ai=False):
    p, t = source["paper"], source["trial"]
    doc = archive.detail(p["id"], p["revision"])
    if doc["fingerprint"] != p["fingerprint"] or doc["assets"] != source["assets"]:
        raise ValueError("The paper no longer matches the selected comparison.")
    for asset in doc["assets"]:
        archive.raw_object(p["id"], p["revision"], asset["kind"])
    reg, edition = protocol._registration(t["id"], source["selected"]["token"])
    if edition != source["selected"]:
        raise ValueError("The registration no longer matches the selected comparison.")
    role_rows = blinding.checks(doc, reg)
    checks = role_rows + allocation.checks(doc, reg) + [_dates(source)]
    for i, c in enumerate(source["checks"], 1):
        # Keep the original comparison intact. The role and guessing checks above
        # own disclosures, timing and participant beliefs in this screen.
        if c["topic"] == "masking":
            info = ((reg.get("designModule") or {}).get("designInfo") or {}).get(
                "maskingInfo"
            ) or {}
            c = methods._masking(info, list(methods._passages(doc)), design_only=True)
            c["title"] = "Masking design"
        checks.append(dict(c, code=c["topic"] + "-" + str(i), role=""))
    protocol._verify(doc, reg, checks)
    pages = plan_evidence.match(source, checks)
    plan_evidence.verify(source, pages)
    for check, refs in zip(checks, pages, strict=True):
        check["plans"] = refs
        check.setdefault("listed", False)
    result = None
    if ai:
        result = integrity_ai.review(doc, checks)
        protocol._verify(doc, reg, [{"publication": result["inputs"]["paper"], "registry": []}])
        by_code = {r["code"]: r for r in checks}
        for lead in result["leads"]:
            row = by_code[lead["code"]]
            passage = result["inputs"]["paper"][lead["paper"] - 1]["text"] if lead["paper"] else ""
            # A local model can nominate a passage for inspection. Never overwrite the rule.
            lead["attention"] = (
                lead["reported"] == "aware"
                and lead["timing"] != "after_assessment"
                and not blinding._EXCEPTION.search(passage)
                and not blinding._LATE.search(passage)
                and (row["listed"] or lead["planned"] == "masked")
            )
    return dict(
        schema="covid-lens/integrity-v1",
        version=VERSION,
        comparison=digest(source),
        source=source,
        checks=checks,
        ai=result,
        numerical=_numbers(source),
    )


def _history(db, pmid, nct):
    return [
        dict(row)
        for row in db.execute(
            """SELECT i.uid,i.created,i.comparison,
        p.article,p.registry,json_extract(i.report,'$.version') version,
        json_extract(i.report,'$.ai.model') model
        FROM integrity_runs i JOIN protocol_reviews p ON p.uid=i.comparison
        WHERE p.pmid=? AND p.nct=? ORDER BY i.created DESC,i.uid""",
            (pmid, nct),
        )
    ]


def _saved(db, pmid, nct, uid):
    row = db.execute("SELECT comparison,report FROM integrity_runs WHERE uid=?", (uid,)).fetchone()
    if not row:
        raise ValueError("No matching integrity screen.")
    report = json.loads(row["report"])
    if (
        digest(report) != uid
        or report["comparison"] != row["comparison"]
        or report["source"] != protocol._saved(db, pmid, nct, row["comparison"])
    ):
        raise ValueError("The saved integrity screen failed its integrity check.")
    return report


def _notes(db, uid):
    return [
        dict(r)
        for r in db.execute(
            "SELECT * FROM integrity_decisions WHERE uid=? ORDER BY id DESC", (uid,)
        )
    ]


def _archive(report):
    source = report["source"]
    p, t = source["paper"], source["trial"]
    uid = digest(report)
    payload = archive.encode(report)
    if len(payload.encode()) > 13 * 1024 * 1024:
        raise ValueError("This integrity screen is too large to archive.")
    with archive.connection() as db:
        db.execute(
            """INSERT INTO protocol_reviews VALUES(?,?,?,?,?,?,?) ON CONFLICT(uid) DO NOTHING""",
            (
                report["comparison"],
                p["id"],
                p["revision"],
                t["id"],
                t["revision"],
                now(),
                archive.encode(source),
            ),
        )
        db.execute(
            "INSERT INTO integrity_runs VALUES(?,?,?,?) ON CONFLICT(uid) DO NOTHING",
            (uid, report["comparison"], now(), payload),
        )
        _saved(db, p["id"], t["id"], uid)
    return uid


def _decide(db, uid, report, args):
    if (
        not isinstance(args.get("code"), str)
        or args["code"] not in {r["code"] for r in report["checks"]}
        or args.get("decision")
        not in (
            "confirm",
            "dismiss",
            "defer",
        )
    ):
        raise ValueError("Select an observation and decision.")
    for key, limit in (("reviewer", 100), ("rationale", 3000)):
        s = args.get(key)
        if not isinstance(s, str) or not 1 <= len(s.strip()) <= limit or "\0" in s:
            raise ValueError("Supply the reviewer name and interpretation.")
    db.execute(
        """INSERT INTO integrity_decisions(uid,code,decision,reviewer,rationale,created)
        VALUES(?,?,?,?,?,?)""",
        (
            uid,
            args["code"],
            args["decision"],
            args["reviewer"].strip(),
            args["rationale"].strip(),
            now(),
        ),
    )


def index():
    data = protocol.index()
    linked = {
        pair["paper"]["id"] for pair in data["items"] if pair["link"] != "Historical link only"
    }
    extra = [
        p
        for p in audit.index()["items"]
        if p["id"] not in linked and p["status"] in ("indexed", "updated", "retracted")
    ]
    with archive.connection() as db:
        for i in data["items"]:
            past = _history(db, i["paper"]["id"], i["trial"]["id"])
            i["screen"] = past[0] if past else None
    return dict(
        items=data["items"],
        missing=data["missing"],
        extra=extra,
        version=VERSION,
        model=integrity_ai.MODEL,
    )


def dispatch(request):
    if not isinstance(request, dict):
        raise ValueError("Invalid screen request.")
    action = request.get("action")
    if action == "index":
        return index()
    pmid, nct = request.get("pmid", ""), request.get("nct", "")
    if (
        not isinstance(pmid, str)
        or not isinstance(nct, str)
        or not protocol.PMID.fullmatch(pmid)
        or not protocol.NCT.fullmatch(nct)
        or nct.upper() != nct
    ):
        raise ValueError("Choose a publication and registration.")
    uid = request.get("uid")
    comparison = request.get("comparison")
    for value in (uid, comparison):
        if value is not None and (not isinstance(value, str) or not protocol.HEX.fullmatch(value)):
            raise ValueError("Invalid screen or comparison identifier.")
    if uid and comparison:
        raise ValueError("Select a saved screen or comparison.")
    if action == "run":
        if uid or type(request.get("ai")) is not bool:
            raise ValueError("Select the review mode.")
        source = _source(pmid, nct, comparison)
        if request.get("basis") != digest(source):
            raise ValueError("The evidence changed. Open the latest screen before running.")
        report = build(source, request["ai"])
        if not comparison and digest(_source(pmid, nct)) != report["comparison"]:
            raise ValueError("The source changed during this run. Review the current edition.")
        uid = _archive(report)
    elif action not in ("view", "decide", "download") or (action != "view" and not uid):
        raise ValueError("Select a saved integrity screen.")
    if action == "download":
        with archive.connection() as db:
            record = dict(uid=uid, report=_saved(db, pmid, nct, uid), decisions=_notes(db, uid))
            return {"payload": archive.encode(record)}
    if not uid:
        source = _source(pmid, nct, comparison)
        with archive.connection() as db:
            uid = next(
                (
                    x["uid"]
                    for x in _history(db, pmid, nct)
                    if x["comparison"] == digest(source) and x["version"] == VERSION
                ),
                None,
            )
        if not uid:
            report = build(source)
    with archive.connection() as db:
        if uid:
            report = _saved(db, pmid, nct, uid)
        if action == "decide":
            _decide(db, uid, report, request)
        editions = {s["id"]: s for s in archive.current_sources(db)}
        stale = any(
            editions[x["id"]]["fingerprint"] != x["fingerprint"]
            for x in (report["source"]["paper"], report["source"]["trial"])
        )
        return dict(
            report=report,
            uid=uid,
            stale=stale,
            history=_history(db, pmid, nct),
            decisions=_notes(db, uid) if uid else [],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    cmd.add_parser("bridge")
    arg = cmd.add_parser("batch")
    arg.add_argument("--ai", action="store_true")
    for action in ("view", "run"):
        arg = cmd.add_parser(action)
        arg.add_argument("pmid")
        arg.add_argument("nct")
        arg.add_argument("--comparison")
        if action == "run":
            arg.add_argument("--ai", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "batch":
            for pair in index()["items"]:
                if pair["link"] == "Historical link only":
                    continue
                pmid, nct = pair["paper"]["id"], pair["trial"]["id"]
                source = _source(pmid, nct)
                view = dispatch(
                    dict(action="run", pmid=pmid, nct=nct, ai=args.ai, basis=digest(source))
                )
                print(pmid, nct, len(view["report"]["checks"]), view["uid"], flush=True)
            return 0
        data = json.load(sys.stdin) if args.action == "bridge" else vars(args)
        if args.action == "run":
            data.update(basis=digest(_source(args.pmid, args.nct, args.comparison)))
        print(archive.encode(dispatch(data)))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as e:
        print(
            archive.encode(
                dict(
                    error=str(e)
                    if isinstance(e, ValueError)
                    else "Check sources and local archive."
                )
            )
        )
        return int(args.action != "bridge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
