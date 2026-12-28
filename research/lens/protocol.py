"""Compare pinned publications, trial registrations and linked analysis plan extracts offline."""

import argparse
import base64
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
import sqlite3
import sys

from . import archive, amendments, history, methods, outcomes, plans

VERSION = "1.0.0"
NCT = re.compile(r"\bNCT[0-9]{8}\b", re.I)
PMID = re.compile("[1-9][0-9]{0,8}")
HEX = re.compile("[a-f0-9]{64}")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _pin(value):
    if type(value) is not int or not 1 <= value <= 2147483647:
        raise ValueError("A saved source version is required.")
    return value


def _ids(doc):
    return {
        match.upper()
        for text in [
            doc["abstract"],
            doc["article_abstract"],
            *(s["text"] for s in doc["sections"]),
        ]
        for match in NCT.findall(text)
    }


def _link(doc, nct, registry, ids=None):
    if ids is None:
        ids = _ids(doc)
    listed = any(
        r["id"] == doc["id"] and r["relation"] == "Registry reference (result)"
        for r in registry["related"]
    )
    if nct in ids:
        return "Multiple trial IDs in article" if len(ids) > 1 else "Trial ID in article"
    return "Result listed by registry" if listed and not ids else ""


def _summaries(db, pmid=None, nct=None):
    query = "SELECT uid,pmid,article,nct,registry,saved FROM protocol_reviews"
    where = " WHERE pmid=? AND nct=?" if pmid else ""
    rows = db.execute(query + where + " ORDER BY saved DESC", (pmid, nct) if pmid else ())
    return [dict(row) for row in rows]


def index():
    sources = archive.listing()
    trials = {
        s["id"]: archive.detail(s["id"], s["revision"])
        for s in sources
        if s["coverage"] == "registry"
    }
    papers = [s for s in sources if s["coverage"] != "registry"]
    with archive.connection() as db:
        saved = {(x["pmid"], x["nct"]): x for x in reversed(_summaries(db))}
    items = []
    missing = []
    for paper in papers:
        doc = archive.detail(paper["id"], paper["revision"])
        ids = _ids(doc)
        for key in sorted(ids - trials.keys()):
            missing.append({"paper": paper, "nct": key})
        for nct, trial in trials.items():
            linked = _link(doc, nct, trial, ids)
            previous = saved.get((doc["id"], nct))
            if not linked and not previous:
                continue
            items.append(
                {
                    "paper": paper,
                    "trial": trial["history"][0],
                    "link": linked or "Historical link only",
                    "saved": previous,
                }
            )
    items.sort(key=lambda i: i["trial"]["id"])
    return {
        "items": items,
        "missing": missing,
        "sources": len(sources),
        "trials": len(trials),
        "version": VERSION,
    }


def _registration(nct, token):
    if re.fullmatch("v[1-9][0-9]{0,8}", token):
        revision = int(token[1:])
        raw = archive.raw_object(nct, revision, "registry")
        protocol = json.loads(raw)["protocolSection"]
        if protocol["identificationModule"]["nctId"] != nct:
            raise ValueError("Trial identifier mismatch.")
        return protocol, {
            "token": token,
            "posted": amendments.posted(protocol, "lastUpdatePostDateStruct"),
            "hash": sha256(raw).hexdigest(),
            "submitted": protocol.get("statusModule", {}).get("lastUpdateSubmitDate", ""),
        }
    result = history.load(nct, token)
    return result["protocolSection"], {
        "token": token,
        "hash": token,
        "posted": result["summary"]["posted"],
        "submitted": result["summary"]["submitted"],
    }


def _verify(doc, protocol, checks):
    passages = {s["locator"]: s["text"] for s in doc["sections"]}
    passages.update(abstract=doc["abstract"], article_abstract=doc["article_abstract"])
    for check in checks:
        for ref in check["publication"]:
            if not ref["text"] or ref["text"] not in passages.get(ref["locator"], ""):
                raise ValueError("An article passage could not be located in the selected version.")
        for ref in check["registry"]:
            value = {"protocolSection": protocol}
            try:
                for key in re.findall(r"[^.\[\]]+", ref["locator"]):
                    value = value[int(key)] if isinstance(value, list) else value[key]
            except (KeyError, IndexError, ValueError, TypeError):
                raise ValueError("A registry field could not be located.") from None
            if not ref["text"] or ref["text"] not in str(value):
                raise ValueError("An excerpt differs from the selected registry field.")


def build(pmid, nct, article, registry, selection, baseline):
    doc = archive.detail(pmid, _pin(article))
    trial = archive.detail(nct, _pin(registry))
    link = _link(doc, nct, trial)
    if not link:
        raise ValueError(
            "No matching trial ID or registry results citation for this article version."
        )
    for asset in doc["assets"]:
        archive.raw_object(pmid, article, asset["kind"])
    protocol, selected = _registration(nct, selection)
    previous = None
    differences = []
    if baseline:
        old, previous = _registration(nct, baseline)
        if not (previous["posted"] and previous["posted"] < selected["posted"]):
            raise ValueError("Choose an earlier record with a distinct posting date.")
        differences = amendments.changes(old, protocol)
    checks = outcomes.compare(doc, protocol) + methods.compare(doc, protocol)
    _verify(doc, protocol, checks)
    plan_docs = plans.listing(nct, registry)
    for plan in plan_docs:
        if plan["saved"]:
            plans.raw(nct, registry, plan["filename"])
    paper = next(x for x in doc["history"] if x["revision"] == article)
    registration = next(x for x in trial["history"] if x["revision"] == registry)
    # Pin the observation that created this edition. Later unchanged refreshes
    # should never detach reviewer decisions by changing the content digest.
    paper = dict(paper, checked=paper["captured"])
    registration = dict(registration, checked=registration["captured"])
    return {
        "schema": "covid-lens/protocol-v1",
        "version": VERSION,
        "paper": paper,
        "trial": registration,
        "link": link,
        "assets": doc["assets"],
        "selected": selected,
        "baseline": previous,
        "differences": differences,
        "registered": amendments.outcomes(protocol),
        "checks": checks,
        "plans": plan_docs,
        "first_posted": amendments.posted(protocol, "studyFirstPostDateStruct"),
        "started": amendments.posted(protocol, "startDateStruct"),
        "completed": amendments.posted(protocol, "primaryCompletionDateStruct"),
    }


def save(pmid, nct, **options):
    report = build(pmid, nct, **options)
    payload = archive.encode(report)
    if len(payload.encode()) > 10 * 1024 * 1024:
        raise ValueError("The protocol comparison exceeds the 10 MiB limit.")
    uid = sha256(payload.encode()).hexdigest()
    with archive.connection() as db:
        db.execute(
            """INSERT INTO protocol_reviews VALUES (?,?,?,?,?,?,?)
                  ON CONFLICT(uid) DO NOTHING""",
            (uid, pmid, options["article"], nct, options["registry"], now(), payload),
        )
    return uid


def _saved(db, pmid, nct, uid):
    row = db.execute(
        "SELECT report FROM protocol_reviews WHERE uid=? AND pmid=? AND nct=?", (uid, pmid, nct)
    ).fetchone()
    if not row or sha256(row["report"].encode()).hexdigest() != uid:
        raise ValueError("Missing or damaged protocol comparison for this pair.")
    return json.loads(row["report"])


def view(pmid, nct, uid=None):
    paper = archive.detail(pmid)
    trial = archive.detail(nct)
    with archive.connection() as db:
        runs = _summaries(db, pmid, nct)
        if not runs and not _link(paper, nct, trial):
            raise ValueError("No trial link is available for this pair.")
        uid = uid or (runs[0]["uid"] if runs else None)
        report = _saved(db, pmid, nct, uid) if uid else None
        notes = db.execute(
            "SELECT * FROM protocol_decisions WHERE uid=? ORDER BY id DESC", (uid,)
        ).fetchall()
    versions = [_registration(nct, "v" + str(s["revision"]))[1] for s in trial["history"]]
    for s in history.status(nct)["versions"]:
        if not any(v["hash"] == s["sha256"] for v in versions):
            versions.append(
                {
                    "token": s["sha256"],
                    "posted": s["posted"],
                    "submitted": s["submitted"],
                    "hash": s["sha256"],
                }
            )
    return {
        "uid": uid,
        "report": report,
        "runs": runs,
        "decisions": [dict(x) for x in notes],
        "editions": versions,
        "articles": paper["history"],
        "trial": trial["history"][0],
        "available": plans.listing(nct, trial["revision"]),
    }


def decide(pmid, nct, uid, position, decision, reviewer, rationale):
    if decision not in ("confirm", "dismiss", "defer") or type(position) is not int:
        raise ValueError("Choose a finding and a valid decision.")
    if not all(
        isinstance(s, str) and 1 <= len(s.strip()) <= limit
        for s, limit in [(reviewer, 100), (rationale, 3000)]
    ):
        raise ValueError("Supply the reviewer name and a reason.")
    with archive.connection() as db:
        report = _saved(db, pmid, nct, uid)
        if not 1 <= position <= len(report["checks"]):
            raise ValueError("Unknown check.")
        db.execute(
            """INSERT INTO protocol_decisions(uid,position,decision,reviewer,rationale,created)
                    VALUES (?,?,?,?,?,?)""",
            (uid, position, decision, reviewer.strip(), rationale.strip(), now()),
        )


def dispatch(request):
    if not isinstance(request, dict):
        raise ValueError("Invalid protocol command.")
    action = request.get("action")
    if action == "index":
        return index()
    nct = request.get("nct")
    if not isinstance(nct, str) or not NCT.fullmatch(nct) or nct.upper() != nct:
        raise ValueError("Select an NCT identifier.")
    if action == "history":
        history.import_snapshot(nct, base64.b64decode(request["data"], validate=True))
        return {"ok": True}
    if action == "file":
        return {"bytes": base64.b64encode(history.raw(nct, request["digest"])).decode()}
    if action in ("collect", "pdf", "pages"):
        revision = _pin(request["registry"])
        name = request["filename"]
        if action == "collect":
            plans.collect(nct, revision, name)
            return {"ok": True}
        if action == "pdf":
            return {"bytes": base64.b64encode(plans.raw(nct, revision, name)).decode()}
        return plans.read(nct, revision, name)
    pmid = request.get("pmid")
    if not isinstance(pmid, str) or not PMID.fullmatch(pmid):
        raise ValueError("Select a PMID.")
    uid = request.get("uid")
    if uid is not None and (not isinstance(uid, str) or not HEX.fullmatch(uid)):
        raise ValueError("Choose a valid review digest.")
    if action == "save":
        uid = save(
            pmid, nct, **{k: request[k] for k in ("article", "registry", "selection", "baseline")}
        )
    elif action == "decide":
        decide(
            pmid,
            nct,
            uid,
            **{k: request[k] for k in ("position", "decision", "reviewer", "rationale")},
        )
    elif action != "view":
        raise ValueError("Unsupported protocol action.")
    return view(pmid, nct, uid)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    cmd.add_parser("bridge")
    cmd.add_parser("index")
    cmd.add_parser("batch")
    for action in ("save", "view"):
        p = cmd.add_parser(action)
        p.add_argument("pmid")
        p.add_argument("nct")
        if action == "save":
            p.add_argument("--article", type=int)
            p.add_argument("--registry", type=int)
            p.add_argument("--selection")
            p.add_argument("--baseline", default="")
        else:
            p.add_argument("--uid")
    args = parser.parse_args()
    try:
        if args.action == "batch":
            failed = False
            for item in index()["items"]:
                if item["link"] == "Historical link only":
                    continue
                pmid = item["paper"]["id"]
                nct = item["trial"]["id"]
                revision = item["trial"]["revision"]
                try:
                    uid = save(
                        pmid,
                        nct,
                        article=item["paper"]["revision"],
                        registry=revision,
                        selection=f"v{revision}",
                        baseline="",
                    )
                    print(pmid, nct, uid, flush=True)
                except ValueError as exc:
                    print(pmid, nct, str(exc), file=sys.stderr)
                    failed = True
            return int(failed)
        if args.action == "save":
            args.article = args.article or archive.detail(args.pmid)["revision"]
            args.registry = args.registry or archive.detail(args.nct)["revision"]
            args.selection = args.selection or f"v{args.registry}"
        request = json.load(sys.stdin) if args.action == "bridge" else vars(args)
        print(archive.encode(dispatch(request)))
    except (ValueError, KeyError, TypeError, sqlite3.Error, OSError) as exc:
        print(
            archive.encode(
                {
                    "error": str(exc)
                    if isinstance(exc, ValueError)
                    else "Check source versions and local storage."
                }
            )
        )
        return int(args.action != "bridge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
