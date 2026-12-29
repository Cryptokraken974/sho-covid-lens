"""Private cross-check of Pfizer C4591001 S1 events. Only totals go to stdout.

Run from research with the trial dependencies, zstd and Poppler pdftotext:
    python -m scripts.pfizer_serious_narratives PRIVATE_DIRECTORY

Use the private input layout of pfizer_diaries plus the S1 six-month supporting
narratives PDF at pfizer-verification/support.pdf and the two six-month adverse
event appendices as listing.pdf (S1) and ado6.pdf (S211) in the same folder.
Use mode 0600. Expected SHA-256 digests are below. No PDF text or record-level
output is written.
"""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

SUPPORT_SHA256 = "c459a0c728c6a1001c267b45e1332ba899d4733f5aeef7334abec1aa13feabaa"
TOKEN = re.compile(r"\b\d{8}\b")
SAE = re.compile(r"\bsae\b")
MONTHS = [
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def normalize(value):
    return " ".join(value.lower().split())


def extract(path, digest):
    check(
        path.is_file() and not path.stat().st_mode & 0o077,
        "Use an owner-only support PDF",
    )
    check(
        hashlib.sha256(path.read_bytes()).hexdigest() == digest,
        "Wrong PDF release",
    )
    result = subprocess.run(
        ["pdftotext", "-layout", "-enc", "UTF-8", str(path), "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    check(result.returncode == 0, "Support extraction failed")
    return result.stdout.decode("utf-8").split("\f")


def pages_for(path, keys):
    index = defaultdict(list)
    pages = extract(path, SUPPORT_SHA256)
    check(sum(bool(p.strip()) for p in pages) == 3697, "Unexpected extraction coverage")
    for page in pages:
        for key in keys.intersection(TOKEN.findall(page)):
            index[key].append(normalize(page))
    return index


def literal(value):
    check(bool(value), "Empty match term")
    return re.compile(r"(?<!\w)" + re.escape(value) + r"(?!\w)")


def cooccurs(page, term, date, serious):
    """Match literal source text to a nearby onset date and, for SAEs, marker."""
    for text in term.finditer(page):
        for day in date.finditer(page):
            lo, hi = sorted([text.start(), day.start()])
            if hi - lo > 50:
                continue
            if not serious or any(
                max(hi, m.start()) - min(lo, m.start()) <= 240
                for m in SAE.finditer(page)
            ):
                return True
    return False


def check_rows(rows, index):
    with_page = matched = multiple = preferred = 0
    serious = rows.AESER.eq("Y").all()
    for row in rows.itertuples():
        pages = index.get(row.SUBJID, [])
        with_page += int(bool(pages))
        day = datetime.strptime(row.AESTDTC[:10], "%Y-%m-%d")
        date = literal(f"{day.day:02}{MONTHS[day.month - 1]}{day.year}")
        term = literal(normalize(row.AETERM))
        candidates = [page for page in pages if cooccurs(page, term, date, serious)]
        matched += int(len(candidates) == 1)
        multiple += int(len(candidates) > 1)
        preferred += int(
            len(candidates) == 1
            and bool(literal(normalize(row.AEDECOD)).search(candidates[0]))
        )
    return with_page, matched, multiple, preferred


def cohort(root):
    # Defer data-frame and XPORT imports until the private verification runs.
    from scripts.pfizer_diaries import (
        KEY,
        ROOT,
        daily,
        dates,
        metadata,
        participants,
        read,
        read_diaries,
        summaries,
    )

    dirs = [root, root / "pfizer-day0", root / "trial-integrity-20261229"]
    meta = metadata()
    p = participants(dirs)
    q, reported = summaries(dirs, meta, p)
    daily(dirs, meta, p, q, reported)
    weeks = q.loc[q.negative, ["ref_day", "BDCSRDT", "AGE"]].reset_index()
    ae = read(dirs, "ae", "AESEQ AESTDTC AECAT AEDECOD AETERM AESER")
    linked = ae[ae.AECAT.eq("ADVERSE EVENT")].merge(weeks, on=KEY, how="inner")
    day = dates(linked.AESTDTC)
    rows = linked[
        day.between(linked.ref_day, linked.ref_day + 6) & day.le(linked.BDCSRDT)
    ].copy()
    check(not rows.duplicated([KEY, "AESEQ"]).any(), "Overlapping event windows")
    analysis_meta = next(
        row
        for row in json.loads((ROOT / "files.json").read_text())
        if row["id"] == "pfizer-adae"
    )
    fields = "SUBJID AESEQ AESTDTC AECAT AEDECOD AETERM AESER"
    analysis = read_diaries(dirs, "adae", fields, analysis_meta)
    join = [KEY, *fields.split()[1:]]
    paired = rows.merge(analysis, on=join, how="inner", validate="1:1")
    check(len(paired) == len(rows), "Review event linkage")
    check(paired.SUBJID.str.fullmatch(TOKEN).all(), "Unexpected key format")
    check(paired.AESER.isin(["Y", "N"]).all(), "Unresolved seriousness")
    return paired


LISTINGS = {
    "s1": (
        "listing.pdf",
        "16.2.7.4.1",
        "ef65b488c7417fe17945e34f6865ac7498ff7e959ec58a3effb4a7f070973128",
    ),
    "s211": (
        "ado6.pdf",
        "16.2.7.2.1",
        "cf23ae7c742deb7a2d91af66a83b8673ccb1d20cd225f667e03c4e662fe8b8f9",
    ),
}


def bbox(path, number):
    from xml.etree import ElementTree

    result = subprocess.run(
        ["pdftotext", "-bbox", "-f", str(number), "-l", str(number), str(path), "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    check(result.returncode == 0, "Listing layout extraction failed")
    xml = ElementTree.fromstring(result.stdout)
    for word in xml.iter("{http://www.w3.org/1999/xhtml}word"):
        x, y = float(word.attrib["xMin"]), float(word.attrib["yMin"])
        if 140 < y < 533:
            yield number * 600 + y, x, word.text


def clean(text):
    return re.sub("[^a-z0-9]", "", text.lower())


def listing_rows(path, release, keys):
    """Recover sponsor listing rows from fixed PDF columns, including page wraps."""
    _, section, digest = LISTINGS[release]
    adolescent = release == "s211"
    pages = extract(path, digest)
    hits = [
        i
        for i, p in enumerate(pages, 1)
        if section in p and keys.intersection(TOKEN.findall(p))
    ]
    # Subject headers or the last lines of a wrapped term may cross a page.
    selected = sorted(
        {
            i + k
            for i in hits
            for k in (-1, 0, 1)
            if 1 <= i + k <= len(pages) and section in pages[i + k - 1]
        }
    )
    words = sorted(word for i in selected for word in bbox(path, i))
    starts = [
        y - (0 if adolescent else 11.52)
        for y, x, t in words
        if t == "C4591001" and 90 < x < 135
    ]
    events = [
        (y, t[0])
        for y, x, t in words
        if re.fullmatch(r"[YN]/[YN]", t) and 680 < x < 705
    ]
    labels = defaultdict(list)
    for y, x, t in words:
        token = TOKEN.search(t) if 90 < x < 135 else None
        if token:
            candidates = [s for s in starts if 0 < y - s < 325]
            if candidates:
                labels[max(candidates)].append(token[0])
    for i, (y, serious) in enumerate(events):
        before = [u for u in starts if u <= y + 1]
        if not before or len(labels[max(before)]) != 1:
            continue
        start = max(before)
        key = labels[start][0]
        if key not in keys or y - start > 590:
            continue
        stop = events[i + 1][0] if i + 1 < len(events) else y + 80
        dates = [
            t.lower()
            for yy, x, t in words
            if abs(y - yy) < 1
            and 365 <= x < 390
            and re.fullmatch(r"\d{2}[A-Z]{3}20\d\d", t)
        ]
        if len(dates) != 1:
            continue
        # The column prints the preferred term followed by the investigator text.
        fragments = sorted(
            (round(yy), x, t)
            for yy, x, t in words
            if y - 0.9 <= yy < stop - 0.9 and (255 if adolescent else 180) <= x < 340
        )
        text = clean(" ".join(t for _, _, t in fragments))
        yield key, dates[0], text, serious


def listings(root, records):
    matched = Counter()
    for release, (name, _, _) in LISTINGS.items():
        subset = records[
            records.AGE.ge(16) if release == "s1" else records.AGE.between(12, 15)
        ]
        expected = Counter()
        for row in subset.itertuples():
            start = datetime.strptime(row.AESTDTC[:10], "%Y-%m-%d")
            date = f"{start.day:02}{MONTHS[start.month - 1]}{start.year}"
            expected[
                (row.SUBJID, date, clean(row.AEDECOD + row.AETERM), row.AESER)
            ] += 1
        check(len(expected) == len(subset), "Repeated target key")
        printed = Counter(
            listing_rows(
                root / "pfizer-verification" / name, release, set(subset.SUBJID)
            )
        )
        for key in expected:
            if printed[key] == 1:
                matched[release] += 1
                matched["serious" if key[-1] == "Y" else "nonserious"] += 1
            if printed[key] > 1:
                matched["ambiguous"] += 1
    return {
        "matched": matched["s1"] + matched["s211"],
        "serious": matched["serious"],
        "nonserious": matched["nonserious"],
        "s1": matched["s1"],
        "s211": matched["s211"],
        "ambiguous": matched["ambiguous"],
        "method": "Compare each event with the six-month adverse event listing for ages 16 and up in S1 Appendix 16.2.7.4.1 or ages 12–15 in the later S211 Appendix 16.2.7.2.1. Require one matching participant, onset date, seriousness flag and combined preferred term and investigator text. Compare letters and digits after reconstructing the wrapped term column.",
        "sha256": {key: value[2] for key, value in LISTINGS.items()},
    }


def build(root):
    records = cohort(root)
    index = pages_for(root / "pfizer-verification" / "support.pdf", set(records.SUBJID))
    serious = records[records.AESER.eq("Y")]
    other = records[records.AESER.eq("N")]
    main = check_rows(serious, index)
    rest = check_rows(other, index)
    return {
        "listing": listings(root, records),
        "target_rows": len(serious),
        "ae_adae_matches": len(serious),
        "unique_support_matches": main[1],
        "preferred_term_matches": main[3],
        "multiple_support_matches": main[2],
        "nonserious_rows": len(other),
        "nonserious_ae_adae_matches": len(other),
        "nonserious_with_subject_page": rest[0],
        "nonserious_matches": rest[1],
        "nonserious_multiple_matches": rest[2],
        "support_sha256": SUPPORT_SHA256,
        "method": "Rebuild blinded seven-day windows with all daily symptom and temperature entries missed but negative weekly summaries. Select separate AE onsets on dose day through day six, then match the analysis file by participant, event sequence, onset, category, verbatim term, preferred term and seriousness.",
        "support_method": "Search only pages with the matching participant token. Require the exact verbatim term and onset date within 50 characters by start position after case and whitespace normalization. For serious events require an SAE marker within a 240-character span of the same two starts. Count only unique matching pages. Check for the preferred term separately on those pages.",
        "limits": "The supporting document contains selected sponsor reports. A match corroborates documentation, without adjudicating diagnosis, causality or the contents of a missing diary. A failed text match cannot establish omission from other reports.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    try:
        result = build(parser.parse_args().root)
    except Exception:  # noqa: BLE001 - prevent parser exceptions from revealing records
        raise SystemExit(
            "Private check failed. Verify the input versions, permissions and dependencies."
        ) from None
    print(json.dumps(result, indent=2))
