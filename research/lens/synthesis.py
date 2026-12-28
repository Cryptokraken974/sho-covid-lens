"""Reproducible, outcome-specific comparisons of curated and reviewer-selected studies."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
import sqlite3
import sys

from . import archive, build, effects, questions as manual

VERSION = "1.0.0"
DEFAULT = "hcq-mortality"
PLAN = build.ROOT / "data" / "synthesis.json"
DOMAINS = ("bias", "inconsistency", "indirectness", "imprecision", "publication")
HASH = re.compile("[0-9a-f]{64}")


def digest(value):
    return sha256(archive.encode(value).encode("utf-8")).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _match(case, spec, library):
    reports = [doc for doc in case["sources"] if doc["role"] == "report"]
    current = [d for d in reports if d["status"] in ("corrected", "current")]
    result = next((r for r in case["results"] if r["id"] == spec["result"]), None)
    if spec["result"] is not None and not result:
        raise ValueError("The plan refers to a missing result.")
    dois = {manual.normalized_doi(d) for d in reports if d["doi"]}
    matches = sorted(
        (s for s in library if s["doi"] and manual.normalized_doi(s) in dois), key=lambda s: s["id"]
    )
    pins = [
        {k: s[k] for k in ("id", "revision", "status", "fingerprint", "doi", "coverage")}
        for s in matches
    ]
    # Do not silently substitute a previous report, a notice, or a more recent unreviewed capture.
    blocked = ""
    if (
        case["state"] == "excluded"
        or any(d["status"] == "retracted" for d in reports)
        or any(d["kind"] == "retraction" for d in case["sources"])
        or any(s["status"] in ("retraction", "retracted") for s in matches)
    ):
        blocked = "Retracted report. Kept for historical review only."
    elif not result or len(current) != 1 or current[0]["id"] != result["document_id"]:
        blocked = "A single, current result has not been selected."
    elif not spec.get("family"):
        blocked = "Participant overlap has not been resolved."
    elif any(s["status"] == "updated" for s in matches) and current[0]["status"] != "corrected":
        blocked = "An update in the library needs verification."
    elif len(matches) > 1:
        blocked = "Several local papers match this report. Resolve the study identity first."
    return dict(
        case=case, result_id=spec["result"], family=spec["family"], local=pins, blocked=blocked
    )


def candidates(cases, plan, claim, library):
    entries = []
    for case in cases:
        if case["claim"]["id"] != claim:
            continue
        spec = plan["comparisons"].get(case["comparison_id"], {"result": None, "family": None})
        entries.append(_match(case, spec, library))
    if not entries or set(plan["comparisons"]) - {e["case"]["comparison_id"] for e in entries}:
        raise ValueError("Check the comparison plan for this question.")

    # Shared control groups and registration collisions require review even if a filter hides one row.
    def keys(entry):
        c = entry["case"]
        values = {
            ("study", c["study"]["id"]),
            ("family", entry["family"]),
            ("trial", c["study"]["registry_id"]),
        }
        for d in c["sources"]:
            if d["role"] == "report":
                values.add(("document", d["id"]))
                values.add(("doi", manual.normalized_doi(d)))
        return {key for key in values if key[1]}

    freq = Counter(k for e in entries if not e["blocked"] for k in keys(e))
    for e in entries:
        if not e["blocked"] and any(freq[k] > 1 for k in keys(e)):
            e["blocked"] = (
                "Possible shared participants or control group. Resolve overlap before combining."
            )
    return entries


def catalog(db=None):
    if db is None:
        with archive.connection() as conn:
            conn.execute("BEGIN")
            return catalog(conn)
    bundle = build.project(json.loads(build.DATA.read_text(encoding="utf-8")))
    plans = json.loads(PLAN.read_text(encoding="utf-8"))
    library = archive.current_sources(db)
    result = {}
    for claim, plan in plans.items():
        rows = candidates(bundle["cases"], plan, claim, library)
        result[claim] = dict(
            version=VERSION,
            input_sha256=bundle["input_sha256"],
            schema="covid-lens/synthesis-v1",
            claim=rows[0]["case"]["claim"],
            studies=rows,
            **{k: plan[k] for k in ("label", "topic", "scope", "direction", "binary")},
        )
    records = db.execute("SELECT * FROM synthesis_questions ORDER BY created DESC")
    for record in records:
        dataset = json.loads(record["dataset"])
        if dataset["claim"]["id"] != record["claim"] or digest(dataset) != record["fingerprint"]:
            raise ValueError("A saved question failed its integrity check.")
        result[record["claim"]] = manual.refresh(dict(dataset, version=VERSION), library)
    return result


def _create(question):
    dataset = manual.prepare(question)
    claim = dataset["claim"]["id"]
    report = analyze(dataset)
    if len(report["included"]) != len(dataset["studies"]):
        raise ValueError("Resolve the missing or incompatible study data first.")
    with archive.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        # Recheck both revisions and competing DOI matches after acquiring the write lock.
        for row in manual.refresh(dataset, archive.current_sources(db))["studies"]:
            if row["blocked"]:
                raise ValueError(row["blocked"])
        db.execute(
            """INSERT INTO synthesis_questions VALUES (?,?,?,?)
                      ON CONFLICT(claim) DO NOTHING""",
            (claim, now(), digest(dataset), archive.encode(dataset)),
        )
        uid = _save(db, report)
    return {"claim": claim, "uid": uid}


def _result(row):
    return next(r for r in row["case"]["results"] if r["id"] == row["result_id"])


def _counts(entry, missing=None):
    r = _result(entry)
    counts = {"id": entry["case"]["id"]}
    for arm in ("treatment", "control"):
        n = r[arm + "_n"]
        randomized = r["randomized_" + arm + "_n"]
        events = r[arm + "_events"]
        if missing and randomized is not None:
            if missing == arm:
                events += randomized - n
            n = randomized
        counts[arm + "_events"] = events
        counts[arm + "_n"] = n
    return counts


def _options(dataset, settings):
    if settings is None:
        return dict(
            metric="rr" if dataset["binary"] else "reported", model="common", primary=False, omit=[]
        )
    if not isinstance(settings, dict) or settings.keys() != {"metric", "model", "primary", "omit"}:
        raise ValueError("Choose valid synthesis settings.")
    metric = settings["metric"]
    model = settings["model"]
    omit = settings["omit"]
    eligible = [e["case"]["id"] for e in dataset["studies"] if not e["blocked"]]
    if (
        metric not in ("rr", "rd", "reported")
        or model not in ("common", "random")
        or (not dataset["binary"] and metric != "reported")
        or ("manual" in dataset and metric == "reported")
        or (metric == "reported" and model != "common")
        or type(settings["primary"]) is not bool
        or not isinstance(omit, list)
        or any(i not in eligible for i in omit)
        or len(omit) != len(set(omit))
    ):
        raise ValueError("Settings do not match this question and evidence set.")
    return dict(settings, omit=sorted(omit))


def _calculate(rows, options, missing=None):
    metric = options["metric"]
    if metric == "reported":
        # Published adjusted/time-to-event estimates are display-only, even if labels coincide.
        included = []
        skipped = []
        for entry in rows:
            result = _result(entry)
            key = entry["case"]["id"]
            if (
                result["interval"]
                and result["estimate"] is not None
                and (result["measure"] == "risk_difference" or result["low"] > 0)
            ):
                included.append(key)
            else:
                skipped.append(dict(id=key, reason="No usable published interval."))
        return dict(included=included, pooled=None, effects=[], skipped=skipped, counts=[])
    counts = [_counts(row, missing) for row in rows]
    summary = effects.summarize(counts, metric, options["model"])
    included = [r["id"] for r in summary["effects"]]
    return dict(included=included, counts=[r for r in counts if r["id"] in included], **summary)


def _sensitivity(rows, options):
    if not rows or options["metric"] == "reported":
        return
    if len(rows) > 1:
        for i, row in enumerate(rows):
            alt = dict(options, omit=sorted([*options["omit"], row["case"]["id"]]))
            yield dict(
                label="Without " + row["case"]["study"]["name"],
                settings=alt,
                **_calculate(rows[:i] + rows[i + 1 :], alt),
            )
        alt = dict(options, model="random" if options["model"] == "common" else "common")
        yield dict(
            label="Random effects" if alt["model"] == "random" else "Common effect",
            settings=alt,
            **_calculate(rows, alt),
        )
    if any(
        (_result(r)["randomized_" + a + "_n"] or 0) > _result(r)[a + "_n"]
        for r in rows
        for a in ("control", "treatment")
    ):
        for arm in ("control", "treatment"):
            yield dict(
                label="Missing events in " + arm + " only",
                settings=None,
                **_calculate(rows, options, arm),
            )


def analyze(dataset, settings=None):
    options = _options(dataset, settings)
    rows = []
    for entry in dataset["studies"]:
        c = entry["case"]
        reason = entry["blocked"]
        if not reason and c["id"] in options["omit"]:
            reason = "Removed in this analysis."
        if not reason and options["primary"] and c["comparison"]["endpoint_role"] != "primary":
            reason = "Restricted to primary outcomes."
        rows.append(dict(entry, reason=reason))
    summary = _calculate([e for e in rows if not e["reason"]], options)
    omitted = {s["id"]: s["reason"] for s in summary["skipped"]}
    for row in rows:
        key = row["case"]["id"]
        if key in omitted:
            row["reason"] = omitted[key]
    selected = [r for r in rows if not r["reason"]]
    return dict(
        dataset,
        basis=digest(dataset),
        studies=rows,
        settings=options,
        sensitivity=list(_sensitivity(selected, options)),
        **summary,
    )


def _save(db, report):
    uid = digest(report)
    db.execute(
        """INSERT INTO syntheses (uid,claim,saved,report) VALUES (?,?,?,?)
                 ON CONFLICT(uid) DO NOTHING""",
        (uid, report["claim"]["id"], now(), archive.encode(report)),
    )
    _read(db, report["claim"]["id"], uid)
    return uid


def _read(db, claim, uid):
    record = db.execute(
        "SELECT report FROM syntheses WHERE uid=? AND claim=?", (uid, claim)
    ).fetchone()
    if not record or sha256(record[0].encode()).hexdigest() != uid:
        raise ValueError("The selected synthesis is unavailable or damaged.")
    result = json.loads(record[0])
    if result["claim"]["id"] != claim:
        raise ValueError("The selected synthesis is unavailable or damaged.")
    return result


def _text(value, limit):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or "\0" in value:
        raise ValueError("Complete the reviewer name and all reasons within the length limits.")
    return value.strip()


def validate_rating(data):
    if (
        not isinstance(data, dict)
        or data.keys() != {"reviewer", "rationale", "level", "domains"}
        or data["level"] not in ("high", "moderate", "low", "very_low")
    ):
        raise ValueError("Select an overall certainty level.")
    domains = data["domains"]
    if not isinstance(domains, list) or len(domains) != len(DOMAINS):
        raise ValueError("Assess all five certainty domains.")
    clean = []
    for domain, key in zip(domains, DOMAINS):
        if (
            not isinstance(domain, dict)
            or domain.keys() != {"id", "concern", "reason"}
            or domain["id"] != key
            or domain["concern"] not in ("none", "serious", "very_serious", "unclear")
        ):
            raise ValueError("Choose one judgment for each certainty domain.")
        clean.append(dict(domain, reason=_text(domain["reason"], 800)))
    return dict(
        data,
        reviewer=_text(data["reviewer"], 100),
        rationale=_text(data["rationale"], 2500),
        domains=clean,
    )


def _ratings(db, uid):
    return [
        dict(row, domains=json.loads(row["domains"]))
        for row in db.execute(
            "SELECT * FROM synthesis_ratings WHERE uid=? ORDER BY id DESC", (uid,)
        )
    ]


def _history(db, claim):
    return [
        dict(row, settings=json.loads(row["settings"]))
        for row in db.execute(
            """
        SELECT s.uid,s.saved, json_extract(report,'$.settings') settings,
        json_array_length(report,'$.included') studies,
        (SELECT level FROM synthesis_ratings g WHERE g.uid=s.uid ORDER BY id DESC LIMIT 1) level
        FROM syntheses s WHERE claim=? ORDER BY s.saved DESC,s.uid""",
            (claim,),
        )
    ]


def dispatch(request):
    if not isinstance(request, dict) or request.get("action") not in (
        "view",
        "sources",
        "create",
        "run",
        "rate",
        "download",
    ):
        raise ValueError("Unknown synthesis operation.")
    action = request["action"]
    if action == "sources":
        return {"sources": manual.options()}
    if action == "create":
        return _create(request["question"])
    claim = request.get("claim", DEFAULT)
    uid = request.get("uid")
    if uid is not None and (not isinstance(uid, str) or not HASH.fullmatch(uid)):
        raise ValueError("Choose a valid analysis identifier.")
    if action == "download":
        with archive.connection() as db:
            report = _read(db, claim, uid)
            return {
                "payload": archive.encode(dict(report=report, uid=uid, ratings=_ratings(db, uid)))
            }
    with archive.connection() as db:
        # Keep eligibility, the basis check and any write on one source snapshot.
        db.execute("BEGIN IMMEDIATE" if action in ("run", "rate") else "BEGIN")
        datasets = catalog(db)
        if claim not in datasets:
            raise ValueError("Unknown synthesis question.")
        dataset = datasets[claim]
        current = digest(dataset)
        questions = [
            dict(
                id=k,
                label=v["label"],
                topic=v["topic"],
                count=sum(not s["blocked"] for s in v["studies"]),
            )
            for k, v in datasets.items()
        ]
        if action == "run":
            if request.get("basis") != current:
                raise ValueError(
                    "The evidence changed. Open the current analysis before making changes."
                )
            report = analyze(dataset, request["settings"])
            uid = _save(db, report)
        elif uid:
            report = _read(db, claim, uid)
        else:
            report = analyze(dataset)
            uid = digest(report)
            if db.execute("SELECT 1 FROM syntheses WHERE uid=?", (uid,)).fetchone():
                _read(db, claim, uid)
        stale = report["basis"] != current
        if action == "rate":
            if not request.get("uid") or stale or not report["included"]:
                raise ValueError("Assess a saved current analysis with eligible evidence.")
            rating = validate_rating(request["rating"])
            db.execute(
                """INSERT INTO synthesis_ratings (uid,reviewer,rationale,level,domains,created)
                       VALUES (?,?,?,?,?,?)""",
                (
                    uid,
                    rating["reviewer"],
                    rating["rationale"],
                    rating["level"],
                    archive.encode(rating["domains"]),
                    now(),
                ),
            )
        history = _history(db, claim)
        return dict(
            uid=uid,
            report=report,
            stale=stale,
            history=history,
            questions=questions,
            ratings=_ratings(db, uid),
            saved=any(r["uid"] == uid for r in history),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    cmd.add_parser("bridge")
    cmd.add_parser("batch", help="Save the default for each question.")
    for name in ("view", "run"):
        p = cmd.add_parser(name)
        p.add_argument("claim", nargs="?", default=DEFAULT)
        if name == "view":
            p.add_argument("--uid")
        else:
            p.add_argument("--metric", choices=["rr", "rd", "reported"])
            p.add_argument("--model", choices=["common", "random"], default="common")
            p.add_argument("--primary", action="store_true")
            p.add_argument("--omit", action="append", default=[])
    args = parser.parse_args()
    try:
        if args.action == "batch":
            with archive.connection() as db:
                db.execute("BEGIN IMMEDIATE")
                datasets = catalog(db)
                for key, dataset in datasets.items():
                    report = analyze(dataset)
                    print(key, len(report["included"]), _save(db, report))
            return 0
        if args.action == "run":
            ds = catalog().get(args.claim)
            if not ds:
                raise ValueError("Unknown synthesis question.")
            request = dict(
                action="run",
                claim=args.claim,
                basis=digest(ds),
                settings=dict(
                    metric=args.metric or _options(ds, None)["metric"],
                    model=args.model,
                    primary=args.primary,
                    omit=args.omit,
                ),
            )
        else:
            request = json.load(sys.stdin) if args.action == "bridge" else vars(args)
        print(archive.encode(dispatch(request)))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        print(
            archive.encode(
                {
                    "error": str(exc)
                    if isinstance(exc, ValueError)
                    else "Check evidence and storage."
                }
            )
        )
        return int(args.action != "bridge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
