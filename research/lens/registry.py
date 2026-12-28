"""Project selected fields of the current ClinicalTrials.gov v2 study record.

Field definitions: https://clinicaltrials.gov/data-api/about-api/study-data-structure
"""

import json
import re

from .transport import fetch


# Restrict the snapshot at the source. Do not fetch contacts, site lists,
# citations with author names, document contents or the separate results module.
FIELDS = (
    "NCTId,BriefTitle,OfficialTitle,StatusModule,DesignModule,OutcomesModule,"
    "ReferencePMID,ReferenceType,LargeDocumentModule,HasResults,BriefSummary,"
    "LeadSponsorClass,LeadSponsorName,ArmGroupLabel,ArmGroupType,EligibilityModule"
)


def _object(parent, field):
    child = parent.get(field, {})
    if not isinstance(child, dict):
        raise ValueError(f"Invalid registry object {field}")
    return child


def _items(parent, field):
    items = parent.get(field, [])
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise ValueError(f"Invalid registry list {field}")
    return items


def _text(value):
    if isinstance(value, list):
        return ", ".join(_text(part) for part in value)
    if isinstance(value, str):
        return value.strip()
    if type(value) is int:
        return str(value)
    if value is not None:
        raise ValueError("Invalid registry field")
    return ""


def _qualified(data, field):
    value, kind = _text(data.get(field)), _text(data.get("type"))
    return f"{value} ({kind.lower()})" if value and kind else value


def _extract(study, protocol):
    sections = []
    warnings = [
        "Selected fields from the current registration. Earlier registry versions, "
        "linked files and results tables were not imported."
    ]

    def section(heading, locator, fields):
        lines = [f"{label} · {value}" for label, raw in fields if (value := _text(raw))]
        if lines:
            sections.append(
                {
                    "heading": heading,
                    "locator": "protocolSection." + locator,
                    "text": "\n".join(lines),
                }
            )

    status = _object(protocol, "statusModule")
    dates = [
        ("First posted", "studyFirstPostDateStruct"),
        ("Study start", "startDateStruct"),
        ("Primary completion", "primaryCompletionDateStruct"),
        ("Study completion", "completionDateStruct"),
        ("Results first posted", "resultsFirstPostDateStruct"),
        ("Last update posted", "lastUpdatePostDateStruct"),
    ]
    section(
        "Registry timeline",
        "statusModule",
        [
            ("Study status", status.get("overallStatus")),
            *((label, _qualified(_object(status, key), "date")) for label, key in dates),
        ],
    )
    design = _object(protocol, "designModule")
    info = _object(design, "designInfo")
    masking = _object(info, "maskingInfo")
    section(
        "Design and masking",
        "designModule",
        [
            ("Study type", design.get("studyType")),
            ("Phase", design.get("phases")),
            ("Enrollment", _qualified(_object(design, "enrollmentInfo"), "count")),
            ("Allocation", info.get("allocation")),
            ("Model", info.get("interventionModel")),
            ("Observational model", info.get("observationalModel")),
            ("Purpose", info.get("primaryPurpose")),
            ("Masking", masking.get("masking")),
            ("Masked roles", masking.get("whoMasked")),
            ("Masking description", masking.get("maskingDescription")),
            ("Design description", info.get("interventionModelDescription")),
        ],
    )

    outcomes = _object(protocol, "outcomesModule")
    if not outcomes.get("primaryOutcomes"):
        warnings.append("No registered primary outcome was available in these fields.")
    for group in ("primary", "secondary", "other"):
        field = group + "Outcomes"
        for i, outcome in enumerate(_items(outcomes, field)):
            section(
                f"{group.title()} outcome {i + 1}",
                f"outcomesModule.{field}[{i}]",
                [
                    ("Measure", outcome.get("measure")),
                    ("Time frame", outcome.get("timeFrame")),
                    ("Description", outcome.get("description")),
                ],
            )

    groups = _items(_object(protocol, "armsInterventionsModule"), "armGroups")
    section(
        "Study groups",
        "armsInterventionsModule.armGroups",
        [(_text(group.get("type")) or "Group", group.get("label")) for group in groups],
    )
    eligibility = _object(protocol, "eligibilityModule")
    section(
        "Eligibility",
        "eligibilityModule",
        [
            ("Minimum age", eligibility.get("minimumAge")),
            ("Maximum age", eligibility.get("maximumAge")),
            ("Sex", eligibility.get("sex")),
            ("Criteria", eligibility.get("eligibilityCriteria")),
        ],
    )
    documents = _object(_object(study, "documentSection"), "largeDocumentModule")
    supplements = []
    for doc in _items(documents, "largeDocs"):
        label = " · ".join(_text(doc.get(k)) for k in ("label", "date", "filename") if doc.get(k))
        if label:
            supplements.append(label)
    return {"sections": sections, "tables": [], "supplements": supplements, "warnings": warnings}


def get_registry(key: str) -> tuple[dict, str, bytes, dict]:
    """Fetch one NCT record. Published refers to its first public posting."""
    if not isinstance(key, str) or not re.fullmatch(r"NCT[0-9]{8}", key):
        raise ValueError("Expected NCT followed by eight digits")
    url = f"https://clinicaltrials.gov/api/v2/studies/{key}?fields={FIELDS}"
    raw = fetch(url)
    try:
        study = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Invalid registry JSON") from exc
    if not isinstance(study, dict):
        raise ValueError("Invalid registry record")
    protocol = _object(study, "protocolSection")
    identity = _object(protocol, "identificationModule")
    if identity.get("nctId") != key:
        raise ValueError("Returned registry ID does not match the requested ID")
    title = _text(identity.get("officialTitle")) or _text(identity.get("briefTitle"))
    if not title:
        raise ValueError("Registry record is missing a title")

    status = _object(protocol, "statusModule")
    sponsor = _object(_object(protocol, "sponsorCollaboratorsModule"), "leadSponsor")
    # OTHER may be an individual. Only label unambiguous institutional sponsors.
    classes = ("NIH", "FED", "OTHER_GOV", "INDUSTRY", "NETWORK")
    authors = _text(sponsor.get("name")) if sponsor.get("class") in classes else ""
    related = []
    for ref in _items(_object(protocol, "referencesModule"), "references"):
        pmid = _text(ref.get("pmid"))
        if re.fullmatch(r"[1-9][0-9]{0,8}", pmid):
            relation = _text(ref.get("type")) or "REFERENCE"
            related.append({"id": pmid, "relation": f"Registry reference ({relation.lower()})"})
    meta = {
        "id": key,
        "title": title,
        "authors": authors,
        "venue": "ClinicalTrials.gov",
        "published": _text(_object(status, "studyFirstPostDateStruct").get("date")),
        "doi": "",
        "pmcid": "",
        "abstract": _text(_object(protocol, "descriptionModule").get("briefSummary")),
        "status": "registry",
        "related": related,
        "url": f"https://clinicaltrials.gov/study/{key}",
    }
    return meta, url, raw, _extract(study, protocol)
