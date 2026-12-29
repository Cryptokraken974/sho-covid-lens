"""Private P301 narrative matching. Publish only counts and response_audit.

Use owner-only inputs from scripts.moderna_mi and save the cited sponsor
response as moderna-mi/mi_response45.pdf, Appendix 16.3.1 as mi_cioms.pdf
beside it, and the 11 corresponding electronic forms under moderna-mi/forms/. Keep the case dictionary private.
"""

import hashlib
import re
import subprocess
from collections import Counter
from datetime import datetime

from scripts.moderna_mi import ARMS, document, iso, load, participants, require

RESPONSE_SHA256 = "cb1297af03b200d09c3f61dacbb60fc73d706727cc716cdee84f32a777a680d3"
SOURCES = [
    {
        "title": "FDA biologics reading room · SPIKEVAX related records, P301 case forms",
        "url": "https://www.fda.gov/about-fda/center-biologics-evaluation-and-research-cber/biologics-electronic-reading-room-efoia",
    },
    {
        "title": "P301 appendix 16.3.1 · CIOMS safety reports",
        "url": "https://drive.google.com/file/d/1-0yulDo0rdUupNjZ4Sz1zDmG8fk263Bs/view",
    },
    {
        "title": "P301 Part A · Section 15, serious event narratives",
        "url": "https://drive.google.com/file/d/1HxYlwRHJ784CvvV-gYjHfkoYaW9LE1Th/view",
    },
    {
        "title": "P301 addendum 1 · Section 15, open-label narratives",
        "url": "https://drive.google.com/file/d/1CsGxS50MnhevSjvSET5TQPuVCeWfqhdR/view",
    },
    {
        "title": "FDA request · 13 January 2022",
        "url": "https://phmpt.org/wp-content/uploads/2025/05/84_BLA-125752-0_01-13-2022_Telecon_Information-Reques.pdf",
    },
    {
        "title": "Moderna response 45 · adverse events after any vaccination",
        "url": "https://drive.google.com/file/d/1reEXkp1EocY1Wmcm6a-HtOqL4Wtcznua/view",
    },
    {
        "title": "FDA SPIKEVAX review · myocardial infarction, p. 76",
        "url": "https://www.fda.gov/media/156342/download#page=76",
    },
]
METHODS = [
    "Link the Section 15 narrative by participant and period. Check preferred term, onset date and investigator assessment. Look for an explicit justification separately. Medical history alone cannot tell us why an investigator attributed an event.",
    "Match the MI reference in each narrative to its CIOMS safety report. Check numbered pages in sequence. Separate sender comments citing background risks from the investigator’s own reasoning. Match electronic forms by participant. Troponin mentions in a report or adverse event form need not refer solely to the index MI and do not establish a diagnostic threshold.",
    "In Section 15 count coronary procedures or angiography, ECG and cardiac ultrasound only where a dated entry falls on the onset date or the next seven days. A test entry alone does not establish its result. Missing mentions do not exclude tests or review documented elsewhere.",
    "Compare sponsor reply 45 with blinded adverse events using the three exact requested terms. Match arm, term, most recent dose and onset day with injection as day 1. Preserve repeated events. This narrow comparison excludes the separate acute myocardial infarction term.",
]
FINDINGS = [
    "The 11 sponsor narratives confirm that investigators assessed the heart attacks as unrelated. None provided an explicit event-specific rationale or documented independent MI adjudication in the reviewed text. The 11 linked CIOMS safety reports also record the investigators’ assessments. Ten include separate sender comments agreeing with them. Eight cite medical history or background risk in that assessment. This does not establish cause.",
    "The 19 rows in reply 45 match the three requested terms during the first 28 study days. The same rule after dose two finds 29 additional rows across both groups. The response does not explain the difference. The FDA’s later review reports five versus two heart attacks across the broader definition.",
]
PROCEDURES = {
    "coronary_procedure": r"percutaneous (?:transluminal )?coronary|coronary angi|balloon angi|cardiac cathet|catheteri[zs]ation cardiac|CABG|\bPCI\b|coronary artery bypass",
    "echo": r"echocardiog|cardiac echo",
    "ecg": r"\bE[CK]G\b|electrocardiogra",
}
TERMS = ["Myocardial infarction", "Chest pain", "Chest discomfort"]


def pdf_pages(path):
    raw = subprocess.run(
        ["pdftotext", "-layout", str(path), "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    require(raw.returncode == 0, "Review local PDF extraction")
    return raw.stdout.decode().split("\f")


def selected_narratives(pages, ids):
    """Stop at the next case header, including for participants outside the audit."""
    header = re.compile(r"Participant Number:\s*(US\d{3}[- ]?\d{4})", re.IGNORECASE)
    starts = [
        (idx, match[1].replace("-", "").replace(" ", ""))
        for idx, page in enumerate(pages)
        if (match := header.search(page))
    ]
    out = {}
    for i, (start, code) in enumerate(starts):
        if code not in ids:
            continue
        end = starts[i + 1][0] if i + 1 < len(starts) else len(pages)
        text = " ".join(" ".join(pages[start:end]).split())
        require(
            code not in out and "Narrative Overview" in text,
            "Ambiguous selected narrative",
        )
        out[code] = (text, [start + 1, end])
    require(set(out) == set(ids), "Incomplete narrative coverage")
    return out


def dated_procedure(text, pattern, start):
    """Ignore historical and undated mentions."""
    for date in re.findall(
        r"(?:" + pattern + r")[^0-9]{0,34}?(\d+ [a-z]{3} \d{4}) \(Study Day",
        text,
        re.IGNORECASE,
    ):
        elapsed = (datetime.strptime(date, "%d %b %Y").date() - start.date()).days
        if 0 <= elapsed <= 7:
            return True
    return False


def assess(text, term, start):
    name = re.escape(term)
    require(
        re.search(
            re.escape(start.strftime("%d %b %Y"))
            + r".{0,350}serious adverse event of "
            + name
            + r"\.",
            text,
            re.IGNORECASE,
        ),
        "Check MI term or onset",
    )
    statement = (
        r"The investigator assessed the event of "
        + name
        + r" to be not related to the IP\."
    )
    require(
        len(re.findall(statement, text, re.IGNORECASE)) == 1,
        "Review investigator statement",
    )
    # Manually reviewed sections, pinned to specific PDF hashes in moderna_mi.
    flags = {
        key: dated_procedure(text, pattern, start)
        for key, pattern in PROCEDURES.items()
    }
    flags.update(
        adjudication=bool(
            re.search(r"\badjudicat\w*|\bcommittee\b", text, re.IGNORECASE)
        ),
        troponin=bool(re.search(r"troponin|\bcTn[Ti]\b", text, re.IGNORECASE)),
        cioms=bool(re.search(r"CIOMS Number.{0,720}" + name, text, re.IGNORECASE)),
    )
    require(flags["cioms"], "Check safety report reference")
    names = [
        label
        for key, label in [
            ("coronary_procedure", "coronary procedure or angiography"),
            ("echo", "cardiac ultrasound"),
            ("ecg", "ECG"),
        ]
        if flags[key]
    ]
    note = "Section 15 records the investigator’s assessment without an explicit explanation and refers to a separate CIOMS report."
    if names:
        note += " Entries within seven days of onset include " + ", ".join(names) + "."
    return {
        **flags,
        "verified": True,
        "assessment": "NOT RELATED",
        "reason": None,
        "notes": note,
    }


CIOMS_SHA256 = "12531802fcf036d4af1a8a4cc5fa55a90f75f7161461a693ac635791538d4bf4"
FORMS_SHA256 = "16eefa6eb0649e2cf896256e0184327e5ec30350ae986edd3b9488f9844ed6d6"
CIOMS_ID = r"MOD-\d{4}-\d+"


def cioms_reference(text, term):
    refs = re.findall(
        "(" + CIOMS_ID + r")\s+" + re.escape(term) + r"\b", text, re.IGNORECASE
    )
    require(len(refs) == 1, "Review CIOMS link for MI")
    return refs[0]


def cioms_evidence(text):
    """Distinguish the investigator's attribution from the sender's assessment."""
    require(
        re.search(r"myocardial infar|STEMI", text, re.IGNORECASE)
        and re.search(
            r"investigator assessed.{0,270}not related to (the )?study drug",
            text,
            re.IGNORECASE,
        ),
        "Check CIOMS attribution",
    )
    _, _, sender = text.partition("Case Comment/Sender's Comment:")
    sender = sender.split("Lab Data", 1)[0]
    agrees = bool(
        re.search("considered unrelated to .{1,40}in agreement", sender, re.IGNORECASE)
    )
    context = agrees and bool(
        re.search(
            r"in agreement.{0,280}(?:noting|explained by|confounder|as risk factor)",
            sender,
            re.IGNORECASE,
        )
    )
    require(not sender or agrees, "Review CIOMS sender assessment")
    require(
        not re.search(r"\badjudicat\w*|\bcommittee\b", text, re.IGNORECASE),
        "Review possible MI adjudication",
    )
    return {
        "cioms_linked": True,
        "sender_unrelated": agrees,
        "sender_context": context,
        "cioms_troponin": bool(re.search(r"troponin|\bcTn[Ti]\b", text, re.IGNORECASE)),
    }


def linked_cioms(pages, refs):
    selected = {k: [] for k in refs}
    for i, page in enumerate(pages):
        for ref in set(re.findall(CIOMS_ID, page)).intersection(selected):
            selected[ref].append(i)
    reports = {}
    for ref, indices in selected.items():
        require(
            indices and indices == list(range(indices[0], indices[-1] + 1)),
            "Incomplete CIOMS block",
        )
        start = indices[0]
        if "CIOMS FORM" not in pages[start]:
            # Four cover pages are scans. Their identifiers were checked locally
            # by OCR. Machine counts use only text linked by the report number.
            require(
                start > 0
                and re.search("Page 2 of ", pages[start])
                and len(pages[start - 1].strip()) < 80,
                "Check CIOMS cover",
            )
            start -= 1
        for num, page in enumerate(pages[start + 1 : indices[-1] + 1], start=2):
            require(
                re.search(rf"Page\s+{num}\s+of\s+{indices[-1] - start + 1}\b", page),
                "CIOMS page sequence",
            )
        reports[ref] = cioms_evidence(
            " ".join(" ".join(pages[i] for i in indices).split())
        )
    return reports


def form_evidence(pages):
    codes = set(re.findall(r"\bUS\d{7}\b", pages[0][:400]))
    require(len(codes) == 1, "Check form subject header")
    ae = [" ".join(p.split()) for p in pages if re.search(r"Form:\s+Adverse Events", p)]
    require(
        any(re.search(r"myocardial infar|STEMI", p, re.IGNORECASE) for p in ae),
        "Check adverse event form",
    )
    return codes.pop(), {
        "ecrf": True,
        "ecrf_troponin": any("troponin" in p.lower() for p in ae),
    }


def additional_evidence(root, refs, result):
    folder = root / "moderna-mi"
    cpath = folder / "mi_cioms.pdf"
    require(
        cpath.is_file()
        and not cpath.stat().st_mode & 0o077
        and hashlib.sha256(cpath.read_bytes()).hexdigest() == CIOMS_SHA256,
        "Check CIOMS appendix",
    )
    forms = list((folder / "forms").glob("*.pdf"))
    require(
        len(forms) == len(refs) == len(set(refs.values())) == 11
        and all(not p.stat().st_mode & 0o077 for p in forms),
        "Check owner-only forms",
    )
    digest = hashlib.sha256(
        b"".join(sorted(hashlib.sha256(p.read_bytes()).digest() for p in forms))
    )
    require(digest.hexdigest() == FORMS_SHA256, "Check set of selected forms")
    linked = linked_cioms(pdf_pages(cpath), refs.values())
    forms_by_id = dict(form_evidence(pdf_pages(p)) for p in forms)
    for k, ref in refs.items():
        short = k.rsplit("P301-", 1)[-1].replace("-", "")
        require(short in forms_by_id, "Missing form")
        row = result[k]
        row.update(linked[ref], **forms_by_id[short])
        if row["sender_context"]:
            row["notes"] += (
                " The safety report sender agreed with the classification and cited background risk or medical history."
            )
        elif row["sender_unrelated"]:
            row["notes"] += (
                " The sender agreed without explicitly linking that assessment to background risk."
            )
        else:
            row["notes"] += " No separate sender assessment was located."
        if row["cioms_troponin"]:
            row["notes"] += " The safety report mentions troponin."
        if row["ecrf_troponin"]:
            row["notes"] += " The adverse event forms also mention troponin."


def narrative_evidence(root, cases):
    """Sensitive output. Use only in memory or in an owner-only private file."""
    require(
        cases.USUBJID.is_unique
        and cases.AESER.eq("Y").all()
        and cases.AEREL.eq("NOT RELATED").all(),
        "Check cohort and relationship",
    )
    result = {}
    refs = {}
    for blind, filename in [(True, "mi_blind.pdf"), (False, "mi_body.pdf")]:
        group = cases[cases.blind.eq(blind)]
        ids = {k: k.rsplit("P301-", 1)[-1].replace("-", "") for k in group.USUBJID}
        matched = selected_narratives(pdf_pages(document(root, filename)), ids.values())
        for row in group.itertuples():
            text, pages = matched[ids[row.USUBJID]]
            refs[row.USUBJID] = cioms_reference(text, row.term)
            result[row.USUBJID] = {**assess(text, row.term, row.start), "pages": pages}
    require(len(result) == len(cases), "Review selected narrative linkage")
    additional_evidence(root, refs, result)
    return result


def narrative_counts(subset):
    """Only numeric aggregates. Never return subject keys, locations, dates or text."""
    rows = list(subset.values())
    return {
        "matched": sum(r["verified"] for r in rows),
        "not_related": sum(r["assessment"] == "NOT RELATED" for r in rows),
        "explicit_reason": sum(r["reason"] is not None for r in rows),
        **{
            k: sum(r[k] for r in rows)
            for k in [
                "adjudication",
                "troponin",
                "coronary_procedure",
                "echo",
                "ecg",
                "cioms",
                "cioms_linked",
                "sender_unrelated",
                "sender_context",
                "cioms_troponin",
                "ecrf",
                "ecrf_troponin",
            ]
        },
    }


def response_rows(text):
    """Preserve repetitions. The source splits multi-line terms after the first word."""
    result = Counter()
    for line in text.splitlines():
        m = re.search(
            r"^\s*(mRNA-|Placebo)\s+[MF]\s+\d+\*?\s+(Chest pain|Chest|Myocardial)\s+([12])\s+(\d+)\b",
            line,
        )
        if m:
            term = {
                "Chest pain": "Chest pain",
                "Chest": "Chest discomfort",
                "Myocardial": "Myocardial infarction",
            }[m[2]]
            result[
                (ARMS[0] if m[1] == "mRNA-" else "Placebo", term, int(m[3]), int(m[4]))
            ] += 1
    return result


def response_audit(root):
    path = root / "moderna-mi" / "mi_response45.pdf"
    require(
        path.is_file()
        and not path.stat().st_mode & 0o077
        and hashlib.sha256(path.read_bytes()).hexdigest() == RESPONSE_SHA256,
        "Check owner-only sponsor response 45",
    )
    reply = response_rows("\n".join(pdf_pages(path)))
    p = participants(root)
    a = load(root, "ae", ["AESEQ", "AESTDTC", "AEDECOD"])
    a = a[a.AEDECOD.isin(TERMS) & a.USUBJID.isin(p.index)].copy()
    a["start"] = iso(a.AESTDTC)
    require(
        a.start.notna().all() and not a.duplicated(["USUBJID", "AESEQ"]).any(),
        "Check onset or duplicate AE",
    )
    a = a[a.start.between(a.USUBJID.map(p.TR01SDT), a.USUBJID.map(p.stop))].copy()
    a["arm"] = a.USUBJID.map(p.TRT01P)
    lag1 = (a.start - a.USUBJID.map(p.TR01SDT)).dt.days
    lag2 = (a.start - a.USUBJID.map(p.DOSE2DT)).dt.days
    a["dose"] = lag2.ge(0).astype(int) + 1
    a["day"] = lag2.where(a.dose.eq(2), lag1) + 1
    q = a[a.day.between(1, 28)]

    def multiset(frame):
        return Counter(
            (r.arm, r.AEDECOD, r.dose, int(r.day)) for r in frame.itertuples()
        )

    require(
        reply == multiset(a[lag1.between(0, 27)]) == multiset(q[q.dose.eq(1)])
        and sum(reply.values()) == 19,
        "Check reply arm, terms, doses and onset days",
    )

    def counts(frame):
        return [int(frame.arm.eq(arm).sum()) for arm in ARMS]

    return {
        "rows": [
            {
                "term": t,
                "dose1": counts(q[q.AEDECOD.eq(t) & q.dose.eq(1)]),
                "dose2": counts(q[q.AEDECOD.eq(t) & q.dose.eq(2)]),
            }
            for t in TERMS
        ],
        "in_reply": counts(q[q.dose.eq(1)]),
        "after_second": counts(q[q.dose.eq(2)]),
        "all": counts(q),
        "matched": sum(reply.values()),
        "summary": "FDA asked for three specific event terms within 28 days of either dose. All 19 response rows match study days 1–28. Another 29 event records fall within 28 days after dose 2. The response does not identify the filter used. Counts refer to records, and one person can contribute more than one.",
    }
