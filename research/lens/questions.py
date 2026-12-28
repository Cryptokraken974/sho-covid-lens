"""Build a binary synthesis from reviewer-entered counts and pinned library sources."""

from collections import Counter
from hashlib import sha256
import re
import unicodedata
from urllib.parse import unquote

from . import archive, protocol


_QUESTION = {
    "label": 100,
    "topic": 100,
    "reviewer": 100,
    "horizon": 180,
    "question": 500,
    "population": 500,
    "outcome": 500,
    "rationale": 1500,
}
_STUDY = {"name": 100, "comparator": 180, "locator": 500}
_PINS = {"id", "revision", "fingerprint", "nct", "registry", "trial_hash"}
_COUNTS = {"treatment_events", "treatment_n", "control_events", "control_n"}


def _pairs():
    for pair in protocol.index()["items"]:
        paper, trial = pair["paper"], pair["trial"]
        if (
            pair["link"] != "Historical link only"
            and paper["status"] == "indexed"
            and paper["coverage"] in ("abstract", "full_text")
            and trial["status"] == "registry"
        ):
            yield (
                {
                    "id": paper["id"],
                    "revision": paper["revision"],
                    "fingerprint": paper["fingerprint"],
                    "nct": trial["id"],
                    "registry": trial["revision"],
                    "trial_hash": trial["fingerprint"],
                },
                paper,
                pair["link"],
            )


def options():
    return [
        dict(pins, title=paper["title"] or "PMID " + paper["id"], coverage=paper["coverage"])
        for pins, paper, _ in _pairs()
    ]


def _fields(data, limits, extra):
    if not isinstance(data, dict) or data.keys() != limits.keys() | extra:
        raise ValueError("Check the required question and study fields.")
    clean = data.copy()
    for key, limit in limits.items():
        value = data[key]
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or "\0" in value:
            raise ValueError(f"Provide {key} in 1 to {limit} characters.")
        clean[key] = value.strip()
    return clean


def _study(data):
    s = _fields(data, _STUDY, _PINS | _COUNTS | {"role"})
    if s["role"] not in ("primary", "secondary"):
        raise ValueError("Choose a primary or secondary outcome.")
    if (
        not all(isinstance(s[k], str) for k in ("id", "fingerprint", "nct", "trial_hash"))
        or not protocol.PMID.fullmatch(s["id"])
        or not re.fullmatch(r"NCT[0-9]{8}", s["nct"])
        or not all(protocol.HEX.fullmatch(s[k]) for k in ("fingerprint", "trial_hash"))
        or not all(type(s[k]) is int and 1 <= s[k] <= 2147483647 for k in ("revision", "registry"))
    ):
        raise ValueError("Choose a saved article and registration version.")
    for arm in ("treatment", "control"):
        events, n = s[arm + "_events"], s[arm + "_n"]
        if type(events) is not int or type(n) is not int or not 0 < events < n <= 100_000_000:
            raise ValueError(
                f"Use whole {arm} counts with at least one event and one non-event "
                "and at most 100 million participants."
            )
    return s


def _normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def normalized_doi(paper):
    value = _normalize(unquote(paper["doi"] or ""))
    return re.sub(r"^(?:doi:\s*|(?:https?://)?(?:dx\.)?doi\.org/)", "", value).strip()


def _entry(question, claim, s, paper, link):
    pmid, nct = s["id"], s["nct"]
    # Read each expected asset, including the citation underlying an extracted article.
    archive.raw_object(pmid, s["revision"], "citation")
    if paper["coverage"] == "full_text":
        archive.raw_object(pmid, s["revision"], "article")
    archive.raw_object(nct, s["registry"], "registry")

    key = "paper-" + pmid
    title = paper["title"] or "PMID " + pmid
    source = dict(
        id=pmid,
        title=title,
        venue=paper["venue"] or "PubMed",
        doi=paper["doi"] or None,
        kind="article",
        status=paper["status"],
        published_on=paper["published"],
        url=paper["url"],
        coverage=paper["coverage"],
        supersedes_id=None,
        notice_for_id=None,
        role="report",
    )
    detail = (
        f"Counts entered by {question['reviewer']} for {nct}. {link}. "
        "Check the selected comparison and denominators against the source."
    )
    result = dict(
        id="counts-" + pmid,
        comparison_id=key,
        document_id=pmid,
        locator=s["locator"],
        cutoff=None,
        randomized_treatment_n=None,
        randomized_control_n=None,
        treatment_pct=None,
        control_pct=None,
        measure="none",
        estimate=None,
        low=None,
        high=None,
        interval=None,
        checks=[],
        notes=detail,
        **{k: s[k] for k in _COUNTS},
    )
    study = dict(
        id=nct.lower(),
        registry_id=nct,
        name=s["name"],
        design="Design requires review",
        population=claim["population"],
        intervention=question["topic"],
        comparator=s["comparator"],
    )
    comparison = dict(
        id=key,
        claim_id=claim["id"],
        study_id=study["id"],
        endpoint_role=s["role"],
        label=f"{question['topic']} vs {s['comparator']}",
    )
    case = dict(
        id=key,
        comparison_id=key,
        title=title,
        summary=detail,
        explanation=question["rationale"],
        state="review",
        rule="EXTRACTION",
        claim=claim,
        study=study,
        comparison=comparison,
        sources=[source],
        results=[result],
        evidence=[dict(document_id=pmid, locator=s["locator"], detail=detail)],
    )
    pin = {k: paper[k] for k in ("id", "revision", "status", "fingerprint", "doi", "coverage")}
    return dict(case=case, result_id=result["id"], family=study["id"], local=[pin], blocked="")


def refresh(dataset, library):
    """Block affected comparisons without replacing pinned sources or changing saved reports."""
    latest = {item["id"]: item for item in library}
    dois = Counter(normalized_doi(item) for item in library if item["doi"])
    rows = []
    for s, entry in zip(dataset["manual"]["studies"], dataset["studies"], strict=True):
        paper, trial = latest.get(s["id"]), latest.get(s["nct"])
        reason = ""
        if not paper or not trial:
            reason = "The article or registration is missing from this archive."
        elif paper["status"] != "indexed":
            reason = f"Article status changed to {paper['status']}. Review the source again."
        elif (
            paper["revision"] != s["revision"]
            or paper["fingerprint"] != s["fingerprint"]
            or paper["coverage"] != entry["local"][0]["coverage"]
        ):
            reason = "The article changed. Verify counts in the latest version."
        elif (
            trial["status"] != "registry"
            or trial["revision"] != s["registry"]
            or trial["fingerprint"] != s["trial_hash"]
        ):
            reason = "The registration changed. Verify the trial link and outcome."
        elif dois[normalized_doi(paper)] > 1:
            reason = "Several local papers share this DOI. Resolve possible overlap first."
        rows.append(dict(entry, blocked=reason))
    return dict(dataset, studies=rows)


def prepare(data):
    """Validate the extraction and return an unsaved synthesis dataset."""
    from .synthesis import VERSION

    q = _fields(data, _QUESTION, {"direction", "confirmed", "studies"})
    if q["direction"] not in ("lower", "higher"):
        raise ValueError("Specify whether lower or higher event risk favors treatment.")
    if q["confirmed"] is not True:
        raise ValueError(
            "Confirm the trial links, counts, comparability and absence of shared controls or participants."
        )
    if not isinstance(q["studies"], list) or not 2 <= len(q["studies"]) <= 12:
        raise ValueError("Select 2 to 12 separate trial reports.")
    q["studies"] = [_study(s) for s in q["studies"]]
    for key, label in (("id", "PMID"), ("nct", "trial ID"), ("name", "study name")):
        if len({_normalize(s[key]) for s in q["studies"]}) != len(q["studies"]):
            raise ValueError(f"Each comparison needs a distinct {label}. Check for overlap.")
    fingerprint = sha256(archive.encode(q).encode()).hexdigest()
    claim = dict(
        id="custom-" + fingerprint,
        **{k: q[k] for k in ("question", "population", "outcome", "horizon")},
    )
    pairs = {(p["id"], p["nct"]): (p, paper, link) for p, paper, link in _pairs()}
    rows = []
    for s in q["studies"]:
        pair = pairs.get((s["id"], s["nct"]))
        if not pair or any(s[k] != pair[0][k] for k in _PINS):
            raise ValueError(
                "This article and registration pair is unavailable or changed. Reload the library."
            )
        rows.append(_entry(q, claim, s, pair[1], pair[2]))
    dataset = dict(
        schema="covid-lens/synthesis-v1",
        version=VERSION,
        input_sha256=fingerprint,
        claim=claim,
        manual=q,
        studies=rows,
        label=q["label"],
        topic=q["topic"],
        binary=True,
        direction=q["direction"],
        scope="Reviewer-supplied counts and trial links. Matching source versions cannot establish "
        "accurate extraction, comparable outcomes or independent groups.",
    )
    # Check for source changes during extraction and competing local records with the same DOI.
    for entry in refresh(dataset, archive.listing())["studies"]:
        if entry["blocked"]:
            raise ValueError(entry["blocked"])
    return dataset
