"""Dated edition selection. A historical record never inherits today's publication status."""

from datetime import date, datetime, timezone
import json
import re
from urllib.parse import urlsplit

from . import build, synthesis

START = "2019-12-01"
VERSION = "1.0.0"
PAPERS = {"article", "preprint"}
KEY = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def today():
    return datetime.now(timezone.utc).date().isoformat()


def day(value):
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
        or not START <= value <= today()
    ):
        raise ValueError("Choose a public date from December 2019 through today (UTC).")
    date.fromisoformat(value)
    return value


def url(value):
    p = urlsplit(value)
    if (
        p.scheme != "https"
        or not p.hostname
        or p.username is not None
        or p.password is not None
        or "\\" in value
        or any(c.isspace() or ord(c) < 32 for c in value)
        or p.port == 0
    ):
        raise ValueError("Use a public HTTPS source without credentials.")
    return value


def read(name):
    return json.loads((build.ROOT / "data" / (name + ".json")).read_text(encoding="utf-8"))


def brief(dataset):
    return dict(dataset["claim"], label=dataset["label"], topic=dataset["topic"])


def _paper(case, doc, release, pin=None):
    value = next((r for r in case["results"] if r["document_id"] == doc["id"]), None)
    kind = release["kind"]
    if kind != doc["kind"]:
        raise ValueError("The release does not match the document kind.")
    if value and value["cutoff"] and value["cutoff"] > release["date"]:
        raise ValueError("The analysis cutoff follows the public release.")
    return dict(
        id=doc["id"],
        case_id=case["id"],
        study=case["study"]["name"],
        design=case["study"]["design"],
        role=case["comparison"]["endpoint_role"],
        registry_id=case["study"]["registry_id"],
        date=day(release["date"]),
        kind=kind,
        title=doc["title"],
        venue=doc["venue"],
        url=url(doc["url"]),
        date_url=url(release["url"]),
        locator=release["locator"],
        note=release["note"],
        result=value,
        pin=pin,
        replaces=doc["supersedes_id"],
        applies_to=doc["notice_for_id"],
    )


def _library(dataset, db):
    claim = dataset["claim"]["id"]
    dates = {}
    for row in db.execute("SELECT * FROM timeline_dates WHERE claim=?", (claim,)):
        record = json.loads(row["record"])
        if (
            synthesis.digest(record) != row["fingerprint"]
            or record["source"] != row["source"]
            or record["claim"] != claim
        ):
            raise ValueError("A saved public date failed its integrity check.")
        dates[row["source"]] = record
    records = []
    undated = []
    for entry in dataset["studies"]:
        c = entry["case"]
        doc = c["sources"][0]
        source = doc["id"]
        pin = entry["local"][0]
        release = dates.get(source)
        if entry["blocked"] or not release:
            undated.append(
                dict(
                    id=source,
                    title=doc["title"],
                    revision=pin["revision"],
                    fingerprint=pin["fingerprint"],
                    reason=entry["blocked"]
                    or "An edition-specific public release date needs verification.",
                    can_date=not entry["blocked"],
                )
            )
            continue
        if release["fingerprint"] != pin["fingerprint"]:
            raise ValueError("The public date refers to a different edition.")
        proof = dict(
            release,
            kind="article",
            note="Public date and edition checked by "
            + release["reviewer"]
            + ". Counts entered by "
            + dataset["manual"]["reviewer"]
            + ".",
        )
        records.append(_paper(c, doc, proof, pin))
    return records, undated


def documents(dataset, db):
    if "manual" in dataset:
        records, undated = _library(dataset, db)
    else:
        releases = read("releases")
        records = []
        undated = []
        cases = {row["case"]["id"]: row["case"] for row in dataset["studies"]}
        by_doc = {}
        for case in cases.values():
            for doc in case["sources"]:
                by_doc[doc["id"]] = case
                release = releases.get(doc["id"])
                if not release or not release["date"]:
                    undated.append(
                        dict(
                            id=doc["id"],
                            title=doc["title"],
                            revision=None,
                            fingerprint=None,
                            reason="No verified public release date for this edition.",
                            can_date=False,
                        )
                    )
                    continue
                records.append(_paper(case, doc, release))
        for pre in read("early-reports"):
            if pre["case_id"] not in cases:
                continue
            c = cases[pre["case_id"]]
            later = next(
                (r for r in records if r["id"] == pre["replaced_by"] and r["case_id"] == c["id"]),
                None,
            )
            if (
                not later
                or later["date"] <= pre["date"]
                or later["replaces"]
                or pre["result"]["document_id"] != pre["id"]
            ):
                raise ValueError("Check the early report and replacement chain.")
            later["replaces"] = pre["id"]
            records.append(
                dict(
                    {k: v for k, v in pre.items() if k != "replaced_by"},
                    study=c["study"]["name"],
                    design=c["study"]["design"],
                    role=c["comparison"]["endpoint_role"],
                    registry_id=c["study"]["registry_id"],
                    kind="preprint",
                    pin=None,
                    date_url=url(pre["url"]),
                    replaces=None,
                    applies_to=None,
                    result=dict(pre["result"], checks=[]),
                )
            )
        for name, kind in (("announcements", "announcement"), ("concerns", "concern")):
            for item in read(name):
                c = (
                    cases.get(item.get("case_id"))
                    if kind == "announcement"
                    else by_doc.get(item["applies_to"])
                )
                if not c:
                    continue
                records.append(
                    dict(
                        item,
                        case_id=c["id"],
                        study=c["study"]["name"],
                        design=c["study"]["design"],
                        role=c["comparison"]["endpoint_role"],
                        registry_id=c["study"]["registry_id"],
                        date_url=url(item["url"]),
                        kind=item.get("kind", kind),
                        result=None,
                        pin=None,
                        replaces=None,
                        applies_to=item.get("applies_to"),
                    )
                )
    ids = set()
    for r in records:
        day(r["date"])
        if not KEY.fullmatch(r["id"]) or r["id"] in ids:
            raise ValueError("A document ID is invalid or reused.")
        ids.add(r["id"])
    return sorted(records, key=lambda r: (r["date"], r["id"])), undated


def project(claim, as_of, records, statements):
    """Select the latest unambiguous edition per study. Keep all notices inside the cutoff."""
    day(as_of)
    visible = [r for r in records if r["date"] <= as_of]
    replaced = {r["replaces"] for r in visible if r["replaces"]}
    retracted = {r["applies_to"] for r in visible if r["kind"] == "retraction"}
    # A correction notice without its replacement pauses use of the original.
    displaced = {r["applies_to"] for r in visible if r["kind"] == "correction"}
    candidates = {}
    for r in visible:
        if r["kind"] in PAPERS and r["id"] not in (replaced | retracted | displaced):
            candidates.setdefault(r["case_id"], []).append(r["id"])
    active = [rows[0] for rows in candidates.values() if len(rows) == 1]
    return dict(
        schema="covid-lens/timeline-v1",
        version=VERSION,
        claim=claim,
        as_of=as_of,
        records=visible,
        active=active,
        statements=[s for s in statements if claim["id"] in s["claims"] and s["date"] <= as_of],
    )
