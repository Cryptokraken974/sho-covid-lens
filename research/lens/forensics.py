"""Reproducible, corpus-wide forensic comparisons. No private source files reach this bridge."""

import argparse
from collections import defaultdict
from itertools import combinations
import json
import re
import sqlite3
import sys
from . import (
    archive,
    audit,
    coherence,
    extract,
    figures,
    forensic_context,
    protocol,
    pubbug,
    publications,
    table_reuse,
)
from .synthesis import digest, now

VERSION = "1.0.0"
PATTERN = re.compile(r"\b(?:NCT\d{8}|(?:GSE|PRJNA|PRJEB|SRP|E-MTAB-)\d{3,10})\b", re.I)
MAX_DOCUMENTS = 80


def _identifiers(doc):
    values = {}
    for section in [
        dict(locator="abstract", text=doc["abstract"]),
        dict(locator="article_abstract", text=doc["article_abstract"]),
        *doc["sections"],
    ]:
        text = section["text"]
        for m in PATTERN.finditer(text):
            key = m[0].upper()
            if key not in values:
                values[key] = dict(
                    id=doc["id"],
                    revision=doc["revision"],
                    locator=section["locator"],
                    text=text[max(0, m.start() - 80) : m.end() + 80],
                )
            if len(values) >= 64:
                return values
    return values


def _shared(docs):
    refs = defaultdict(list)
    checked = 0
    findings = []
    limited = False
    for doc in docs:
        links = _identifiers(doc)
        if len(links) >= 64:
            limited = True
        for key, ref in links.items():
            refs[key].append(ref)
    for key, items in refs.items():
        checked += 1
        for a, b in combinations(items, 2):
            if len(findings) >= 80:
                limited = True
                break
            findings.append(
                dict(
                    rule="shared-identifier",
                    state="context",
                    title="Shared identifier · " + key,
                    summary="Two reports mention the same "
                    + ("trial registration." if key.startswith("NCT") else "dataset accession."),
                    detail="Check whether the articles analyze the same people or simply cite a related study. Verify treatment arms, sites and recruitment dates before counting independent evidence.",
                    evidence=[a, b],
                )
            )
    return dict(checked=checked, limited=limited, findings=findings)


def inventory():
    sources = [r for r in archive.listing() if r["status"] in ("indexed", "updated", "retracted")]
    docs = []
    media = []
    papers = []
    for p in sources[:MAX_DOCUMENTS]:
        doc = archive.detail(p["id"], p["revision"])
        if p["coverage"] == "full_text":
            raw = archive.raw_object(p["id"], p["revision"], "article")
            media.extend(figures.catalog(doc, raw))
        docs.append(doc)
        papers.append(
            dict(p, checked=p["captured"], assets=doc["assets"], warnings=doc["warnings"])
        )
    manifest = dict(
        papers=papers,
        media=media,
        omitted=max(0, len(sources) - len(papers)),
        version=VERSION,
        calculator=pubbug.REVISION,
        calculator_hash=pubbug.SOURCE_SHA256,
    )
    if len(archive.encode(manifest).encode()) > 5 * 1024 * 1024:
        raise ValueError("The selected source inventory exceeds the report size limit.")
    return manifest, docs


def _verify(doc):
    for asset in doc["assets"]:
        raw = archive.raw_object(doc["id"], doc["revision"], asset["kind"])
        if asset["kind"] == "citation":
            records = [
                publications._metadata(node)
                for node in extract.parse_xml(raw)
                if node.tag == "PubmedArticle"
            ]
            if (
                len(records) != 1
                or not records[0]
                or any(
                    records[0][field] != doc[field]
                    for field in ("id", "pmcid", "doi", "abstract", "status", "title", "related")
                )
            ):
                raise ValueError("The archived publication no longer matches its PubMed citation.")
        if asset["kind"] == "article":
            parsed = extract.extract_jats(raw)
            parsed["article_abstract"] = parsed.pop("abstract")
            if any(parsed[k] != doc[k] for k in ("tables", "sections", "article_abstract")):
                raise ValueError(
                    "Unable to reproduce the extracted evidence. Inspect the article version."
                )
    if not any(a["kind"] == "citation" for a in doc["assets"]):
        raise ValueError("Missing PubMed citation.")
    if (
        doc["coverage"] == "full_text"
        or doc["sections"]
        or doc["tables"]
        or doc["article_abstract"]
    ) and not any(a["kind"] == "article" for a in doc["assets"]):
        raise ValueError("Missing original article for the reported tables.")


def _arithmetic(docs):
    checked = skipped = replays = failed = 0
    findings = []
    limited = False
    for doc in docs:
        if not doc["tables"]:
            continue
        tables, checks, bound = audit.evaluate(doc)
        limited |= bound
        for c in checks:
            if c["state"] == "unassessed":
                skipped += 1
                continue
            checked += 1
            if c["pubbug"]:
                replays += 1
                if c["pubbug"]["inconclusive"] or c["pubbug"]["error"]:
                    failed += 1
            if c["state"] != "review":
                continue
            if len(findings) >= 120:
                limited = True
                continue
            table = tables[c["table"] - 1]

            def address(row, column, text):
                return dict(
                    id=doc["id"],
                    revision=doc["revision"],
                    locator=f"{table['label']} · row {row}, column {column}",
                    text=text,
                )

            evidence = [
                address(c["row"], c["column"], c["raw"]),
                *(address(**value) for value in c["context"]),
            ]
            detail = c["reason"]
            if c["pubbug"] and not c["pubbug"]["error"] and not c["pubbug"]["inconclusive"]:
                detail += (
                    " PubBug replay · "
                    + c["pubbug"]["formula"]
                    + " = "
                    + c["pubbug"]["result"]
                    + "."
                )
            if c["rule"] == "percentage" and c["computed"] is not None:
                line = f"{c['numerator']:,} of {c['denominator']:,} gives {c['computed']}% at the displayed precision. The paper reports {c['reported']}%."
            else:
                line = c["raw"][:180] + " · Check the printed value and its definition."
            findings.append(
                dict(
                    rule=c["rule"],
                    state="review",
                    title={
                        "percentage": "Percentage mismatch",
                        "p_value": "Check p-value bounds",
                        "interval": "Check confidence interval",
                    }[c["rule"]],
                    summary=line,
                    detail=detail,
                    evidence=evidence,
                )
            )
    return dict(
        checked=checked,
        limited=limited,
        findings=findings,
        unassessed=skipped,
        replays=replays,
        failed=failed,
    )


def build(manifest, docs, ai=False):
    for doc in docs:
        _verify(doc)
        doc["trials"] = sorted(protocol._ids(doc))
    findings = []
    coverage = {}
    for key, out in [
        ("arithmetic", _arithmetic(docs)),
        ("coherence", coherence.scan(docs)),
        ("reuse", table_reuse.scan(docs)),
        ("identifiers", _shared(docs)),
        ("figures", figures.scan(manifest["media"])),
    ]:
        for f in out.pop("findings"):
            f = dict(f, topic="reuse" if key == "identifiers" else key)
            findings.append(dict(f, key=digest(f)))
        coverage[key] = out
    findings = list({f["key"]: f for f in findings}.values())
    findings.sort(key=lambda f: (f["state"] != "review", f["topic"], f["rule"], f["key"]))
    context = forensic_context.select(docs, findings) if ai else None
    return dict(
        schema="covid-lens/forensics-v1",
        basis=digest(manifest),
        manifest=manifest,
        coverage=coverage,
        findings=findings,
        ai=context,
    )


def _pin(value):
    if not isinstance(value, str) or not protocol.HEX.fullmatch(value):
        raise ValueError("Choose a saved forensic report.")
    return value


def _saved(db, uid):
    row = db.execute("SELECT basis,report FROM forensic_runs WHERE uid=?", (_pin(uid),)).fetchone()
    if not row:
        raise ValueError("Unknown forensic report.")
    report = json.loads(row["report"])
    if (
        digest(report) != uid
        or digest(report["manifest"]) != row["basis"]
        or report["basis"] != row["basis"]
    ):
        raise ValueError("The saved report failed verification.")
    return report


def _notes(db, uid):
    return [
        dict(row)
        for row in db.execute(
            "SELECT * FROM forensic_decisions WHERE uid=? ORDER BY id DESC", (uid,)
        )
    ]


def _decide(db, uid, report, request):
    finding = _pin(request.get("finding"))
    if not any(f["key"] == finding for f in report["findings"]) or request.get("decision") not in (
        "confirm",
        "defer",
        "dismiss",
    ):
        raise ValueError("Choose a finding and a valid decision.")
    for key, limit in (("reviewer", 100), ("rationale", 3000)):
        v = request.get(key)
        if not isinstance(v, str) or not 1 <= len(v.strip()) <= limit or "\0" in v:
            raise ValueError("Include a reviewer name and interpretation.")
    db.execute(
        """INSERT INTO forensic_decisions(uid,finding,decision,reviewer,rationale,created) VALUES(?,?,?,?,?,?)""",
        (
            uid,
            finding,
            request["decision"],
            request["reviewer"].strip(),
            request["rationale"].strip(),
            now(),
        ),
    )


def dispatch(req):
    if not isinstance(req, dict):
        raise ValueError("Invalid request.")
    action = req.get("action")
    if action == "image":
        return figures.image(_pin(req.get("hash")))
    if action == "collect":
        pmid = req.get("id")
        name = req.get("filename")
        if (
            not isinstance(pmid, str)
            or not protocol.PMID.fullmatch(pmid)
            or not isinstance(name, str)
        ):
            raise ValueError("Choose a listed article figure.")
        return figures.collect(pmid, protocol._pin(req.get("revision")), name)
    if action not in ("view", "run", "decide", "download"):
        raise ValueError("Unsupported forensic action.")
    uid = req.get("uid")
    if action == "download":
        with archive.connection() as db:
            return dict(
                payload=archive.encode(
                    dict(uid=uid, report=_saved(db, uid), decisions=_notes(db, uid))
                )
            )
    manifest, docs = inventory()
    basis = digest(manifest)
    if action == "run":
        if uid is not None or req.get("basis") != basis or type(req.get("ai")) is not bool:
            raise ValueError("The evidence changed or is incomplete. Reload the current library.")
        if not docs:
            raise ValueError("Import research papers before running checks.")
        report = build(manifest, docs, req["ai"])
        payload = archive.encode(report)
        if len(payload.encode()) > 13 * 1024 * 1024:
            raise ValueError("The report is too large to save.")
        if digest(inventory()[0]) != basis:
            raise ValueError("The library changed. Refresh and retry.")
        uid = digest(report)
        with archive.connection() as db:
            db.execute(
                "INSERT INTO forensic_runs VALUES(?,?,?,?) ON CONFLICT(uid) DO NOTHING",
                (uid, basis, now(), payload),
            )
    with archive.connection() as db:
        history = [
            dict(row)
            for row in db.execute("""SELECT uid,basis,created,
          json_extract(report,'$.ai.model') model FROM forensic_runs ORDER BY created DESC,uid""")
        ]
        if action == "view" and uid is None:
            uid = next((x["uid"] for x in history if x["basis"] == basis), None)
        report = _saved(db, uid) if uid is not None else None
        if action == "decide":
            if not report:
                raise ValueError("Select a saved run to annotate.")
            _decide(db, uid, report, req)
        return dict(
            uid=uid,
            basis=basis,
            manifest=report["manifest"] if report else manifest,
            stale=bool(report and report["basis"] != basis),
            report=report,
            history=history,
            decisions=_notes(db, uid) if uid else [],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    cmd.add_parser("bridge")
    view = cmd.add_parser("view")
    view.add_argument("--uid")
    run = cmd.add_parser("run")
    run.add_argument("--ai", action="store_true")
    args = parser.parse_args()
    try:
        req = json.load(sys.stdin) if args.action == "bridge" else vars(args)
        if args.action == "run":
            req["basis"] = digest(inventory()[0])
        data = dispatch(req)
        if args.action == "run":
            r = data["report"]
            print(
                archive.encode(
                    dict(
                        uid=data["uid"],
                        coverage=r["coverage"],
                        findings=len(r["findings"]),
                        ai=bool(r["ai"]),
                    )
                )
            )
        else:
            print(archive.encode(data))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as e:
        print(
            archive.encode(
                dict(
                    error=str(e)
                    if isinstance(e, ValueError)
                    else "Check the local source files and archive."
                )
            )
        )
        return int(args.action != "bridge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
