"""Screen one approved submission on stdin. The research archive stays local.

Only validated identifiers can reach the existing fixed-host collection clients.
Neither a visitor's link nor their description is used as a network destination,
query, shell argument, file name or instruction. Output is for the private desk.
"""

import html
import json
import os
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import audit, corpus

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "dist" / "covid19"
REPORTS = ROOT / "website" / "reports.json"
MAX_INPUT = 65_536
MAX_SUMMARY = 4800
# These destinations have their own routes outside the narrative reports.
STANDALONE = {
    "request-45": {
        "title": "FDA request 45 · The 29 missing rows",
        "summary": "Moderna’s 28-day response, follow-up and comparison with Pfizer and AstraZeneca.",
        "question": "Does this source explain the scope, correct the table or confirm a second-dose count?",
    },
    "mi-followup": {
        "title": "13 heart attacks in detail",
        "summary": "Moderna dose 2, trial crossover, clinical histories and FDA request 45.",
        "question": "Can the source verify onset, causality or the response to the FDA?",
    },
    "heart-attacks": {
        "title": "Heart attacks from day 0",
        "summary": "Trial heart attacks, timing, crossover and two Pfizer case profiles.",
        "question": "Can the source verify an MI diagnosis, timing, trial denominator or attribution?",
    },
    "pfizer-events": {
        "title": "Pfizer’s 84 adverse events",
        "summary": "Pfizer safety records during missing diary weeks, symptoms, timing and published counts.",
        "question": "Can this source verify the event listings or the counts in a safety report?",
    },
    "diary-audit": {
        "title": "When a missing diary says “no”",
        "summary": "Pfizer diary coding, reaction rates, other trials and hospital data.",
        "question": "Can this source verify the coding, denominators or hospital outcomes?",
    },
    "missing-assessments": {
        "title": "Missed assessments and deaths",
        "summary": "Trial diary gaps, missing samples, fatal events and timing.",
        "question": "Can the source verify a missing assessment, its cause or the sequence of events?",
    },
    "trial-day-zero": {
        "title": "Vaccine trials from day 0",
        "summary": "First-dose events, exclusions, deviations, censoring and unblinding.",
        "question": "Can the source change the cohort, event counts or follow-up available from day 0?",
    },
    "trial-data": {
        "title": "Vaccine trial data audit",
        "summary": "Pfizer, Moderna and AstraZeneca clinical files and outcome reconciliation.",
        "question": "Can the new data verify the reported events, testing rules or measurements?",
    },
    "synthetic": {
        "title": "Synthetic data checks",
        "summary": "Random formulas, seeded sequences and links to published tables.",
        "question": "Can the reported numbers be traced to an original measurement or a documented transformation?",
    },
    "fauci": {
        "title": "Anthony Fauci · COVID-19 statements",
        "summary": "Public statements, primary sources and dated evidence.",
        "question": "Which statement does the source address and what evidence was available when it was made?",
    },
    "flu": {
        "title": "COVID-19 vs seasonal flu",
        "summary": "Hospital admission, intensive care and death by age, sex, comorbidities and period.",
        "question": "Can the study estimate outcomes per 100,000 infections, including infections missed by testing?",
    },
    "mortality": {
        "title": "All-cause mortality explorer",
        "summary": "Matched and crude rates for vaccinated and unvaccinated groups by age, sex and comorbidities.",
        "question": "Can deaths and person-time be counted from vaccination day with comparable follow-up in both groups?",
    },
}
DOI = re.compile(
    r"(?:doi\s*:\s*)?(10\.[0-9]{4,9}/[a-z0-9._();:/+%~-]{1,350})",
    re.IGNORECASE | re.ASCII,
)
TRIAL = re.compile(r"\bNCT[0-9]{8}\b", re.IGNORECASE | re.ASCII)
INSTRUCTIONS = {
    "reports": "Check the study population, comparator, inclusion dates and denominators against the report.",
    "conclusions": "Check whether the endpoint and uncertainty support changing the current wording.",
    "dashboards": "Check units, time zero, follow-up, subgroup coverage and overlap before recalculating any series.",
}
# These are literal search cues. A mention, including a negated mention,
# establishes neither the design used nor an effect of an intervention.
CUES = {
    "death from any cause": r"all[- ]cause (?:mortality|deaths?)|death[s]? from any cause",
    "mortality": r"deaths?|mortality|fatality",
    "hospital care": r"hospitali[sz]\w*|admissions?|icu|intensive care",
    "long COVID": r"long[- ]covid|post[- ]covid|pasc|post[- ]acute sequelae",
    "myocarditis": r"myocarditis|pericarditis",
    "adverse events": r"adverse (?:events?|reactions?)|safety",
    "influenza": r"influenza|flu",
    "randomisation": r"randomi[sz](?:ed|ation)|placebo",
    "masking": r"blind(?:ing|ed)?|unblind\w*|masking",
    "observational design": r"cohort|case[- ]control|observational",
    "survival language": r"survived|survivors?|surviving",
    "person-time": r"person[- ](?:days?|years?|months?)",
    "short time window": r"(?:7|14|21) days?|(?:one|two|three|first) weeks?",
    "prior infection": r"(?:prior|previous|previously) (?:sars-cov-2 |covid-19 )?infect\w*",
    "adjustment": r"adjusted|weighted|standardi[sz]ed|propensity",
    "comorbidity": r"comorbid\w*|charlson|dcci|underlying conditions?",
    "age": r"age|aged|age-specific|elderly|older adults",
    "vaccination": r"vaccin\w*|unvaccinated|bnt162b2|mrna-1273|chadox1\w*",
}
PATTERNS = {
    name: re.compile(r"\b(?:" + expr + r")\b", re.IGNORECASE)
    for name, expr in CUES.items()
}


def clean(value, size=240):
    text = " ".join(str(value).split())
    return (
        "".join(c for c in text[:size] if unicodedata.category(c)[0] != "C")
        .replace("<", "‹")
        .replace(">", "›")
    )


def identifier(value):
    """Recognize provider IDs and their standard links. Never resolve a free-form query."""
    value = value.strip()
    if len(value) > 2048:
        return ""
    if value.lower().startswith("https://"):
        try:
            url = urlsplit(value)
        except ValueError:
            return ""
        host = url.netloc.lower()
        path = unquote(url.path.strip("/"))
        if host in {"doi.org", "dx.doi.org"}:
            match = DOI.fullmatch(path)
            return match[1].lower() if match else ""
        if host == "pubmed.ncbi.nlm.nih.gov" and re.fullmatch(r"[1-9][0-9]{0,8}", path):
            return "PMID:" + path
        if host in {"pmc.ncbi.nlm.nih.gov", "www.ncbi.nlm.nih.gov"} and re.fullmatch(
            r"(?:pmc/)?articles/PMC[1-9][0-9]{0,9}", path, re.IGNORECASE | re.ASCII
        ):
            return path.rsplit("/", 1)[1].upper()
        if host == "clinicaltrials.gov" and re.fullmatch(
            r"(?:study|ct2/show)/NCT[0-9]{8}", path, re.IGNORECASE | re.ASCII
        ):
            return path.rsplit("/", 1)[1].upper()
        return ""
    if match := DOI.fullmatch(value):
        return match[1].lower()
    if match := re.fullmatch(
        r"(?:PMID\s*:?\s*)?([1-9][0-9]{0,8})", value, re.IGNORECASE | re.ASCII
    ):
        return "PMID:" + match[1]
    if match := re.fullmatch(
        r"(?:PMCID\s*:\s*(?:PMC)?|PMC)([1-9][0-9]{0,9})",
        value,
        re.IGNORECASE | re.ASCII,
    ):
        return "PMC" + match[1]
    if TRIAL.fullmatch(value):
        return value.upper()
    return ""


def cited_ids(doc):
    primary = doc["id"] if doc["id"].startswith("NCT") else "PMID:" + doc["id"]
    return [s for s in (primary, identifier(doc["pmcid"]), identifier(doc["doi"])) if s]


def tags(text):
    return {name for name, pattern in PATTERNS.items() if pattern.search(text)}


def passages(doc):
    yield "title", doc["title"]
    yield "abstract", doc["abstract"]
    for index, section in enumerate(doc["sections"], 1):
        yield f"section {index}", section["text"]


def screen(doc, lines):
    lines.append(f"{clean(doc['title'])} · {clean(doc['published'] or 'undated', 16)}")
    lines.append(
        f"Local revision {doc['revision']} · {doc['section_count']} sections · {doc['table_count']} extracted tables."
    )
    if doc["coverage"] == "registry":
        lines.append(
            "Current registration fields only. Earlier versions and registry results were not assessed."
        )
        outcomes = [
            s for s in doc["sections"] if s["heading"].startswith("Primary outcome ")
        ]
        lines.append(f"{len(outcomes)} primary outcomes in the retrieved registration.")
    else:
        status = doc["status"]
        lines.append(f"PubMed status · {status}.")
        if status != "indexed":
            lines.append(
                "Check original and related notices before using this version."
            )
        if doc["coverage"] != "full_text":
            lines.append(
                "Retrieved abstract and citation only."
                if doc["coverage"] == "abstract"
                else "Citation only. No abstract or full text was retrieved."
            )
        else:
            lines.append(
                "Full-text XML extracted. Figures, supplements and patient records were not checked."
            )
        if doc["warnings"]:
            lines.append(
                f"{len(doc['warnings'])} retrieval or extraction warnings in the local archive."
            )
    if doc["related"]:
        links = [
            f"{clean(r['relation'], 36)} PMID {r['id']}" for r in doc["related"][:5]
        ]
        lines.append("Provider links · " + " · ".join(links))
    if not doc["tables"]:
        lines.append("No extracted table arithmetic was available to check.")
        return
    run = audit.view(doc["id"], doc["revision"], run=True)
    stats = run["report"]["summary"]
    lines.append(
        f"Table screening · {stats['matched']} matched, {stats['review']} flagged for review, "
        f"{stats['unassessed']} unassessed. PubBug replays · {stats['replays']}, "
        f"including {stats['inconclusive']} inconclusive."
    )
    if stats["limited"]:
        lines.append("The check limit was reached. Coverage is partial.")
    flagged = [c for c in run["report"]["checks"] if c["state"] == "review"]
    for c in flagged[:3]:
        where = f"Table {c['table']}, row {c['row']}, column {c['column']}"
        finding = c["rule"].replace("_", " ")
        if c.get("computed") is not None and c["rule"] == "percentage":
            finding = f"{c['numerator']}/{c['denominator']} gives {c['computed']}% versus {c['reported']}% printed"
        lines.append(f"{where} · {finding}.")
    lines.append(
        "Check extraction, population and rounding before interpreting any flag. Table numbers use extraction order."
    )


def catalogue_matches(ids, url, trials):
    path = Path(os.environ.get("CVL_CATALOGUE") or SITE / "catalogue.json")
    if not path.is_file():
        return None, []
    papers = json.loads(path.read_text(encoding="utf-8"))["papers"]
    linked, exact = [], []
    for paper in papers:
        forms = [paper.get(f, "") for f in ("url", "doi", "pmid", "pmcid")] + paper.get(
            "aliases", []
        )
        keys = {identifier(str(value)) for value in forms if value}
        trial = identifier(paper.get("trial", ""))
        if (url and url in forms) or ids.intersection(keys):
            exact.append(paper)
        elif trials.intersection(keys) or (trial and trial in (ids | trials)):
            linked.append(paper)
    return exact, linked


def chart(report_id, topics):
    """Read the chart description from the same local build as the public site."""
    path = SITE / "reports" / report_id / "index.html"
    if not path.is_file():
        return None
    match = re.search(r'data-views="([^"]+)"', path.read_text(encoding="utf-8"))
    if not match:
        return None
    views = json.loads(html.unescape(match[1]))

    def similarity(view):
        description = " ".join(view[k] for k in ("title", "scope", "unit", "sentence"))
        return len(topics & tags(description))

    if views:
        view = max(views, key=similarity)
        if similarity(view) >= 2:
            return view
    return None


def reassess(job, ids, doc, lines):
    reports = {r["id"]: r for r in json.loads(REPORTS.read_text(encoding="utf-8"))}
    reports.update(STANDALONE)
    available = {}
    trial_ids = set()
    texts = passages(doc) if doc else [("submitted title", job.get("title", ""))]
    for locator, text in texts:
        # Keep screening bounded even for very long versions.
        chunk = text[:40_000]
        if len(trial_ids) < 20:
            trial_ids.update(m[0].upper() for m in TRIAL.finditer(chunk))
        for label in sorted(tags(chunk)):
            available.setdefault(label, locator)
    if available:
        cues = [f"{label} ({place})" for label, place in list(available.items())[:10]]
        lines.append("Terms to verify in context · " + ", ".join(cues) + ".")
    if trial_ids:
        lines.append(
            "Trial IDs mentioned · "
            + ", ".join(sorted(trial_ids)[:6])
            + ". Check for shared participants."
        )
    matches, linked = catalogue_matches(set(ids), job.get("url", "").strip(), trial_ids)
    selected = list(dict.fromkeys(r for r in job.get("reports", []) if r in reports))
    if matches is None:
        lines.append(
            "Local catalogue unavailable. Recheck for duplicate studies manually."
        )
    else:
        lines.append(
            f"Public catalogue · {len(matches)} source link or identifier matches, {len(linked)} additional trial ID matches."
        )
        for paper in (matches + linked)[:3]:
            lines.append("Compare with " + clean(paper["title"], 135) + ".")
        for paper in matches + linked:
            selected.extend(
                k for k in paper["reports"] if k in reports and k not in selected
            )
    # Use the abstract and title for routing so incidental mentions in
    # references or an unrelated discussion do not nominate reports.
    topics = tags(doc["title"] + " " + doc["abstract"]) if doc else set(available)
    if doc and doc["coverage"] == "registry":
        for sec in doc["sections"]:
            if sec["heading"].startswith("Primary outcome "):
                topics.update(tags(sec["text"]))
    ranked = []
    for key, report in reports.items():
        overlap = topics & tags(
            " ".join(report[s] for s in ("title", "summary", "question"))
        )
        if len(overlap) >= 2 and key not in selected:
            ranked.append((-len(overlap), key))
    suggestions = [key for _, key in sorted(ranked)[:2]]
    if suggestions:
        lines.append(
            "Possible topic overlap only · "
            + ", ".join(reports[k]["title"] for k in suggestions)
            + "."
        )
    for key in selected or suggestions:
        r = reports[key]
        route = key if key in STANDALONE else f"reports/{key}"
        lines.append(f"{r['title']} · /covid19/{route}/ — {r['question']}")
        if key not in STANDALONE and (view := chart(key, topics)):
            lines.append(
                f"Compare “{clean(view['tab'], 48)}” · {clean(view['sentence'], 160)}"
            )
    targets = [k for k in INSTRUCTIONS if k in job.get("targets", [])]
    for target in targets or INSTRUCTIONS:
        lines.append(INSTRUCTIONS[target])
    if not selected and not suggestions:
        lines.append("Choose a relevant report before revising any results.")
    return selected or suggestions


def summary(lines, selected):
    footer = "\nHuman assessment required. No public report, conclusion or dashboard changed."
    text = "\n".join(lines)
    if len(text + footer) > MAX_SUMMARY:
        note = "\nSummary shortened. Some comparisons or checks are omitted."
        if selected:
            note += "\nAll review destinations · " + ", ".join(selected)
        budget = MAX_SUMMARY - len(note + footer)
        text = text[:budget].rsplit("\n", 1)[0] + note
    return text + footer


def failure(message):
    return {
        "status": "failed",
        "summary": message,
        "identifiers": [],
        "reports": [],
        "coverage": "none",
    }


def process(job):
    if (
        not isinstance(job, dict)
        or any(
            not isinstance(job.get(name, ""), str) or len(job.get(name, "")) > 4096
            for name in ("identifier", "url", "title")
        )
        or any(
            not isinstance(job.get(name, []), list)
            or not all(isinstance(s, str) for s in job.get(name, []))
            for name in ("reports", "targets")
        )
    ):
        return failure("Invalid research job. Check the submission fields.")
    supplied = job.get("identifier", "").strip()
    url = job.get("url", "").strip()
    ref = identifier(supplied) if supplied else identifier(url)
    if supplied and not ref:
        return failure(
            "Check the identifier. Use a DOI, PMID, PMCID or ClinicalTrials.gov identifier."
        )
    lines = []
    ids = []
    doc = None
    if ref:
        try:
            key = corpus.resolve(ref.removeprefix("PMID:"))
            doc = corpus.acquire(key)["item"]
        except (ValueError, TimeoutError, ConnectionError):
            return failure(
                "The provider could not supply one verified record. Check the identifier, retry or review the source manually."
            )
        ids = cited_ids(doc)
        other = identifier(url)
        if ref not in ids or (other and other not in ids):
            return failure(
                "The provider identifiers and submitted link disagree. Verify the source edition before continuing."
            )
        lines.append(" · ".join(ids))
        screen(doc, lines)
    elif url.startswith("https://"):
        lines.append(
            "Manual source review required. Only the submitted title and link were compared locally. No paper was downloaded or assessed."
        )
    else:
        return failure("A valid identifier or public HTTPS source is required.")
    selected = reassess(job, ids, doc, lines)
    return {
        "status": "review",
        "summary": summary(lines, selected),
        "identifiers": ids,
        "reports": selected,
        "coverage": doc["coverage"] if doc else "manual",
    }


def main():
    os.umask(0o077)
    if not os.environ.get("LENS_DATA_DIR"):
        os.environ["LENS_DATA_DIR"] = str(
            Path.home() / ".local" / "share" / "covid-lens" / "research"
        )
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT + 1)
        result = (
            process(json.loads(raw))
            if len(raw) <= MAX_INPUT
            else failure("Research job exceeds the input limit.")
        )
    except (
        OSError,
        sqlite3.Error,
        ValueError,
        KeyError,
        TypeError,
        RecursionError,
        OverflowError,
        RuntimeError,
    ):
        # Never pass local paths, private data or a provider response to the website on error.
        result = failure(
            "Research processing did not complete. Check the local archive, site build and job fields before retrying."
        )
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
