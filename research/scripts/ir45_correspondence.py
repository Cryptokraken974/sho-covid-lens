"""Audit Moderna's public BLA correspondence around FDA request 45.

From research use python -m scripts.ir45_correspondence PRIVATE_DIR [--fetch].
Fetch uses curl byte ranges from ICAN's public ZIPs. Keep all records outside
the checkout in a mode 0700 directory. Only an aggregate report goes to stdout.
Requires Poppler and Info-ZIP unzip with Deflate64 support. No case forms or personal details are published.
"""

import argparse
import hashlib
import io
import json
import os
import re
import struct
import subprocess
import tempfile
import zipfile
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

INDEX = "https://icandecide.org/pfizer-12-15-and-moderna-documents/"
BOXES = {
    "fda": (
        "https://fdahhs.ent.box.com/s/3psctdrfhsuz9cmyzufi57z78faps9d9/folder/377788766332",
        21,
        410,
    ),
    "eua": (
        "https://fdahhs.ent.box.com/s/jpvuin4b3ijdw412qedj5nvo45r26l15/folder/434192495650",
        12,
        232,
    ),
}
FINAL = {
    "summary": (
        "https://www.fda.gov/media/155931/download",
        "5eb2efdd64e21130fc19859ea21199c4ec6dc15ab8304a4162846c6b4e635e9b",
    ),
    "approval": (
        "https://www.fda.gov/media/155815/download",
        "78679261acc73da134b09c9205b469cb89087315b19a2d04efdc4d2a41725b43",
    ),
}
SOURCES = [
    ("Moderna S46 · Form FDA 356h", "124hEvOGVDuT93c9jOhIbRw1buiiQGxMT"),
    (
        "FDA IR45 · 13 January, question on p. 1 and deadline on p. 2",
        "https://phmpt.org/wp-content/uploads/2025/05/84_BLA-125752-0_01-13-2022_Telecon_Information-Reques.pdf",
    ),
    (
        "Moderna S46 · signed cover dated 14 January",
        "1IdOxJgT78b_TlH02wYm7xqdRqxaFO1i-",
    ),
    ("Moderna S46 · response to IR45, pp. 1–3", "1reEXkp1EocY1Wmcm6a-HtOqL4Wtcznua"),
    ("FDA IR46 · lot release protocol", "170e_oMIFkfENjxy2mkZlv-GR1VaZg9Bd"),
    ("Moderna S47 · response to IR46", "1f4ovQw6lCnmoemPb3RcLli7yKsHEHZsC"),
    ("FDA IR47 · severe solicited reactions", "1Ba_h21g1e5cZ6z-fuuzHHgM7uNqnvdfm"),
    ("Moderna S49 · response to IR47", "18QyOzVANsacfLOi2JExOHIpIzQgvMoUw"),
    ("FDA IR48 · injection site reactions", "1QfiMUMZzho4Bhy9SlL9DkddBvZs_4nI9"),
    ("Moderna S51 · response to IR48", "1TB0Oj0nTeNbCGaYAP4-5KbLRKzIPGVit"),
    ("FDA IR49 · labeling", "1tgO2keTc5n7X9e1RcGo0hMnOS3voZfeb"),
    ("Moderna S52 · response to IR49", "1AbqD2O2SSo0LZdQBLLTEPNjaEp2llJd8"),
    ("FDA summary basis for regulatory action", FINAL["summary"][0]),
    ("FDA approval letter", FINAL["approval"][0]),
    ("Moderna S55 · periodic safety update cover", "15wyQgId_LAxmziisUZUhfEuCTaw7R_a8"),
    ("FDA · periodic safety review", "1yqbeL5LMvgDXrbi614Zdzy5t2XFGEx99"),
    ("FDA · dermatographism request", "1imtADLIatJmpRbDlAmmf-fDVpwGlaMAb"),
    ("Moderna S57 · dermatographism response", "1v7Z02lQtoMzl4jtN-VbYyCSfm4ZQkmgi"),
    ("FDA · hepatitis request", "1yw4zJtXx8dmKQN88h343RsGVrkxzZS2f"),
    ("ICAN · FDA releases, Full Moderna Productions", INDEX),
    ("FDA Box · BLA filenames", BOXES["fda"][0]),
    ("FDA Box · EUA filenames", BOXES["eua"][0]),
    (
        "Moderna S55 · periodic benefit-risk evaluation report, July–December 2021",
        "19w1nkCtjC4hhl2Bf_suHsiS_NrcPk9W8",
    ),
]
TOPICS = {
    46: "IR45 · chest symptoms and myocardial infarction",
    47: "IR46 · lot release protocol template",
    48: "Updated prescribing information",
    49: "IR47 · severe fatigue and joint pain",
    50: "Launch lot meeting minutes",
    51: "IR48 · delayed injection site reactions and labeling",
    52: "IR49 · revised prescribing information",
    53: "Final labeling",
    55: "Second periodic safety report covering July–December 2021",
    57: "Dermatographism safety request",
}
NAME_RE = re.compile(r"(?:\bir|_ir|req(?:uest)?)[ #_-]*0*45\b", re.IGNORECASE)
SEQUENCE = re.compile(r"125752_S(\d+)_M(\d)")
REGULATOR = re.compile(r"^(\d+)[a-zA-Z]?_BLA 125752-\d+_(\d\d-\d\d-2022)_([A-Za-z]+)")
REFERENCE = r"\b125752/0*46\b|\b(?:ir|information request)\s*#?\s*0*45\b|\b(?:amendment|seq(?:uence)?)\s*(?:no\.?|#)?\s*0*46\b"
TOPIC = r"\bchest\s+(?:pain|discomfort)\b|\binfarct\w*|\b(?:MI|AMI|STEMI|NSTEMI)\b|heart attack"
CANDIDATE = (
    r"\b(?:replac\w*|correct\w*|resubmi\w*|amend\w*|revis\w*|omitt\w*|miss(?:ed|ing))\b"
)


def check(ok, why):
    if not ok:
        raise ValueError(why)


def fetch(url, *args):
    return subprocess.check_output(
        ["curl", "-fsSL", "--max-time", "180", "--retry", "2", *args, url]
    )


def local(path, url, online, *args):
    if online and not path.exists():
        path.write_bytes(fetch(url, *args))
    check(path.is_file() and not path.stat().st_mode & 0o077, "Missing or shared input")
    return path.read_bytes()


def archive_index(root, online):
    html = local(root / "archives.html", INDEX, online).decode()
    urls = sorted(
        set(
            re.findall(
                r'href="(https://ican-public\.s3(?:\.us-east-1)?\.amazonaws\.com/productions/\d+/md-production-\d+\.zip)"',
                html,
            )
        )
    )
    check(len(urls) == 24, "Check release index")
    entries = {}
    for url in urls:
        tag = url[-10:-4]
        header = root / (tag + ".hdr")
        tail = local(
            root / (tag + ".tail"),
            url,
            online,
            "-D",
            str(header),
            "--range",
            "-240000",
            "--max-filesize",
            "240000",
        )
        match = re.search(
            r"Content-Range: bytes (\d+)-(\d+)/(\d+)", header.read_text(), re.IGNORECASE
        )
        check(match and int(match[3]) - int(match[1]) == len(tail), "Check ZIP range")
        with zipfile.ZipFile(io.BytesIO(tail)) as archive:
            for item in archive.infolist():
                check(item.filename not in entries, "Duplicate archive filename")
                entries[item.filename] = (url, int(match[1]) + item.header_offset, item)
    check(len(entries) == 3295, "Review changed ZIP directories")
    return entries


def deflate64(raw, size, crc):
    """Wrap one Deflate64 stream for Info-ZIP builds with USE_DEFLATE64."""
    fields = (21, 0, 9, 0, 33, crc, len(raw), size, 1, 0)
    head = struct.pack("<I5H3I2H", 0x04034B50, *fields) + b"x"
    center = struct.pack("<I6H3I5H2I", 0x02014B50, 21, *fields, 0, 0, 0, 0, 0) + b"x"
    end = struct.pack(
        "<I4H2IH", 0x06054B50, 0, 0, 1, 1, len(center), len(head) + len(raw), 0
    )
    with tempfile.NamedTemporaryFile(suffix=".zip") as temp:
        temp.write(head + raw + center + end)
        temp.flush()
        return subprocess.check_output(["unzip", "-p", temp.name, "x"])


def attachment(name):
    """Keep distinct drafts, final versions, administrative forms and safety report."""
    s = SEQUENCE.search(name)
    if not s or not 46 <= int(s[1]) <= 57 or selection(name):
        return None
    if "form-356h" in name:
        label = "form"
    elif "lot-release" in name:
        label = "lot_protocol"
    elif "pbrer" in name:
        label = "pbrer"
    elif "labeling" in name:
        ext = Path(name).suffix[1:]
        edition = (
            "redline"
            if "redline" in name
            else "clean"
            if "clean" in name
            else "prescribing"
            if "prescribing" in name or "4218202" in name
            else "recipient"
        )
        label = "label_" + ext + " " + edition
    else:
        raise ValueError("Check attachment type")
    return f"S{s[1]} {label}"


def docx_text(path):
    """Read runs, tracked deletions, comments, headers and footers in Word XML."""
    result = []
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if not re.fullmatch(
                r"word/(?:document|header\d*|footer\d*|comments|footnotes|endnotes)\.xml",
                name,
            ):
                continue
            root = ET.fromstring(z.read(name))
            for p in root.findall(".//{*}p"):
                result.append(
                    "".join(
                        node.text or ""
                        for node in p.iter()
                        if node.tag.rsplit("}", 1)[-1] in ("t", "delText", "instrText")
                    )
                )
    text = " ".join(" ".join(result).split())
    check(len(text) > 100, "Check Word text")
    return text


def pbrer_pages(path):
    """Extract the large safety report in order from disjoint page ranges."""
    total = int(
        re.search(
            r"Pages:\s*(\d+)", subprocess.check_output(["pdfinfo", str(path)]).decode()
        )[1]
    )

    def chunk(i):
        raw = subprocess.check_output(
            [
                "pdftotext",
                "-layout",
                "-f",
                str(i),
                "-l",
                str(min(i + 999, total)),
                str(path),
                "-",
            ],
            stderr=subprocess.DEVNULL,
        ).decode()
        return [
            " ".join(p.split()) for p in raw.rstrip("\n").removesuffix("\f").split("\f")
        ]

    with ThreadPoolExecutor(max_workers=4) as pool:
        pages = [
            p for section in pool.map(chunk, range(1, total + 1, 1000)) for p in section
        ]
    check(len(pages) == total, "Check safety report pagination")
    return pages


def pbrer_search(pages):
    patterns = {
        "reference": REFERENCE,
        "chest_pain": r"\bchest\s+pain\b",
        "chest_discomfort": r"\bchest\s+discomfort\b",
        "myocardial_infarction": r"\bmyocardial\s+infarction\b",
        "placebo": r"\bplacebo\b",
        "period": r"\b28 days\b",
        "part_a": r"\bPart A\b",
        "p301": r"\bP301\b",
        "request_scope": r"\bwithin 28 days of any vaccination\b",
        "request_name": r"\b(?:IR|information request)[\s:#-]*0*45\b",
    }
    hits = {
        k: {i for i, page in enumerate(pages) if re.search(pat, page, re.IGNORECASE)}
        for k, pat in patterns.items()
    }
    joint = (
        hits["chest_pain"] & hits["chest_discomfort"] & hits["myocardial_infarction"]
    )
    return {
        "pdf_pages": len(pages),
        "sparse_pages": sum(len(p) < 160 for p in pages),
        "matching_pages": {k: len(v) for k, v in hits.items()},
        "all_three_terms": len(joint),
        "three_and_placebo": len(joint & hits["placebo"]),
        "three_and_part_a": len(joint & hits["part_a"]),
        "three_and_28_days": len(joint & hits["period"]),
        "any_term_and_p301": len(
            hits["p301"]
            & (
                hits["chest_pain"]
                | hits["chest_discomfort"]
                | hits["myocardial_infarction"]
            )
        ),
        "three_and_p301": len(joint & hits["p301"]),
    }


def read_document(root, entry, online):
    url, offset, info = entry
    name = info.filename
    check(
        Path(name).name == name and name.endswith((".pdf", ".docx")),
        "Only selected documents",
    )
    path = root / "docs" / name
    if online and not path.exists():
        size = info.compress_size + 1024
        b = b"".join(
            fetch(
                url,
                "--range",
                f"{offset + j}-{offset + min(j + 5000000, size) - 1}",
                "--max-filesize",
                "5000000",
            )
            for j in range(0, size, 5000000)
        )
        check(b[:4] == b"PK\x03\x04" and info.compress_type in [0, 8, 9], "ZIP format")
        start = 30 + sum(struct.unpack_from("<HH", b, 26))
        raw = b[start : start + info.compress_size]
        data = (
            zlib.decompress(raw, -15)
            if info.compress_type == 8
            else deflate64(raw, info.file_size, info.CRC)
            if info.compress_type == 9
            else raw
        )
        check(
            zlib.crc32(data) == info.CRC and len(data) == info.file_size,
            "Download mismatch",
        )
        path.write_bytes(data)
    check(
        path.is_file() and not path.stat().st_mode & 0o077,
        "Missing or shared correspondence",
    )
    data = path.read_bytes()
    check(
        zlib.crc32(data) == info.CRC and len(data) == info.file_size,
        "Archive member mismatch",
    )
    return path


def selection(name):
    f = REGULATOR.search(name)
    if f and f[2] >= "01-13-2022":
        return "FDA " + name.split("_")[0]
    s = SEQUENCE.search(name)
    if s and 46 <= int(s[1]) <= 57 and s[2] == "1":
        for pattern, label in [
            ("cover-", "cover"),
            ("rsp-fda", "reply"),
            ("mtng-mins", "minutes"),
            ("S46_M1_form", "form"),
        ]:
            if pattern in name:
                return f"S{s[1]} {label}"
    return None


def terms(text):
    return {
        k
        for k, pattern in [
            ("reference", REFERENCE),
            ("requested_terms", TOPIC),
            ("revision_words", CANDIDATE),
        ]
        if re.search(pattern, text, re.IGNORECASE)
    }


def pdf_pages(path):
    data = subprocess.check_output(
        ["pdftotext", "-layout", str(path), "-"], stderr=subprocess.DEVNULL
    ).decode()
    return [
        " ".join(p.split()) for p in data.rstrip("\n").removesuffix("\f").split("\f")
    ]


def box_count(root, label, online):
    url, pages, count = BOXES[label]
    dest = root / (label + ".json")
    if online and not dest.exists():
        rows = []
        for i in range(1, pages + 1):
            page = fetch(url + "?page=" + str(i)).decode()
            check(f'"pageNumber":{i},' in page, "Check FDA index pagination")
            rows += [
                {"id": k, "name": n}
                for k, n in re.findall(
                    r'"type":"file","id":(\d+),[^{}]*?"name":"([^"]+)","itemSize":\d+',
                    page,
                )
            ]
        dest.write_text(json.dumps(rows))
    rows = json.loads(dest.read_text())
    check(len(rows) == len({r["id"] for r in rows}) == count, "Review FDA inventory")
    check(
        not any(
            re.search(
                r"_S4[5-9]|_S5[0-9]|BLA.125752|req45|rsp.fda|correspondence",
                r["name"],
                re.IGNORECASE,
            )
            for r in rows
        ),
        "Check FDA filename candidates",
    )
    return count


def build(root, online=False):
    check(
        root.is_dir()
        and not root.stat().st_mode & 0o077
        and not root.resolve().is_relative_to(Path(__file__).resolve().parents[2]),
        "Use a private directory outside the repository",
    )
    for name in ["docs", "final"]:
        (root / name).mkdir(mode=0o700, exist_ok=True)
    entries = archive_index(root, online)
    filings = Counter(
        int(s[1])
        for n in entries
        if (s := SEQUENCE.search(n)) and 46 <= int(s[1]) < 5000
    )
    check(set(filings) == set(TOPICS), "Review later amendments")
    named = [n for n in entries if NAME_RE.search(n)]
    check(
        len(named) == 1 and selection(named[0]) == "S46 reply",
        "Review possible replacement filing",
    )
    docs = {}
    hashes = {}
    counts = Counter()
    sparse = 0
    pages = 0
    for n, entry in entries.items():
        key = selection(n) or attachment(n)
        if not key:
            continue
        check(key not in docs, "Duplicate correspondence role")
        docs[key] = read_document(root, entry, online)
        counts[
            REGULATOR.search(n)[3] if key.startswith("FDA ") else key.split()[1]
        ] += 1
    for name, (url, digest) in FINAL.items():
        path = root / "final" / (name + ".pdf")
        check(
            hashlib.sha256(local(path, url, online)).hexdigest() == digest,
            "Review updated FDA final documents",
        )
        docs[name] = path
    text = {}
    pbrer = {}
    for key, path in docs.items():
        hashes[key] = hashlib.sha256(path.read_bytes()).hexdigest()
        if path.suffix == ".docx":
            text[key] = docx_text(path)
            continue
        pp = pbrer_pages(path) if key == "S55 pbrer" else pdf_pages(path)
        if key == "S55 pbrer":
            pbrer = pbrer_search(pp)
        pages += len(pp)
        sparse += sum(len(p) < 160 for p in pp)
        text[key] = " ".join(pp)
    check(
        hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
        == "c3e5509aa2530084f80d262597f9621421ae0378ddc55a6645fedd88d952e873",
        "Recheck source set and manual review",
    )
    signals = {k: terms(t) for k, t in text.items()}
    refs = sorted(k for k, v in signals.items() if "reference" in v)
    topics = sorted(k for k, v in signals.items() if "requested_terms" in v)
    check(
        len(docs) == 91 and counts["Telecon"] == 15 and counts["cover"] == 10,
        "Review document scope",
    )
    check(
        set(topics)
        == {
            "FDA 84",
            "S46 reply",
            "S53 label_pdf recipient",
            "S53 label_docx recipient",
            "S55 pbrer",
        }
        and set(refs) == {"FDA 84", "S46 cover", "S46 reply", "S46 form"},
        "Review unexpected search hits",
    )
    check(
        all(
            "within 28 days of any vaccination" in text[k] and "Dose 1 or 2" in text[k]
            for k in ["FDA 84", "S46 reply"]
        ),
        "Check question scope",
    )
    check("10 AM EST on January 14, 2022" in text["FDA 84"], "Verify deadline")
    check(
        pbrer["pdf_pages"] == 13123
        and pbrer["all_three_terms"] == 71
        and pbrer["any_term_and_p301"] == 5
        and not any(
            pbrer[k]
            for k in (
                "three_and_placebo",
                "three_and_p301",
                "three_and_part_a",
                "three_and_28_days",
            )
        ),
        "Review safety report matches",
    )
    timeline = []
    for seq, topic in TOPICS.items():
        letter = text[f"S{seq} cover"]
        date = re.search(r"(?:January|February|March) \d{1,2}, 2022", letter)
        check(
            date and re.search(rf"Sequence No\.?\s+00{seq}\b", letter),
            "Check letter date and sequence",
        )
        timeline.append(
            {
                "sequence": seq,
                "date": date[0],
                "subject": topic,
                "members": filings[seq],
                "reviewed": sum(k.startswith(f"S{seq} ") for k in docs),
            }
        )
    check(timeline[0]["date"] == "January 14, 2022", "Check S46 cover date")
    return {
        "coverage": {
            "archives": 24,
            "members": len(entries),
            "bla_members": sum("125752" in n for n in entries),
            "named_replies": len(named),
            "fda_records": sum(k.startswith("FDA ") for k in docs),
            "sponsor_members": sum(filings.values()),
            "sponsor_reviewed": sum(k.startswith("S") for k in docs),
            "final_fda_documents": 2,
            "documents": len(docs),
            "pdfs": len(docs) - counts["label_docx"],
            "docx": counts["label_docx"],
            "pdf_pages": pages,
            "pages": pages,
            "sparse_pages": sparse,
            "by_type": dict(sorted(counts.items())),
            "box_filename_only": {
                label: box_count(root, label, online) for label in BOXES
            },
        },
        "timeline": timeline,
        "pbrer": pbrer,
        "hits": {
            "request_or_sequence": refs,
            "symptom_or_infarction": topics,
            "revision_words": sum("revision_words" in s for s in signals.values()),
        },
        "findings": [
            "FDA asked for either injection in Part A and requested an amendment by 10 a.m. EST on 14 January 2022. The response header uses the 13 January request date. Moderna’s cover for sequence 0046 is dated 14 January. The accompanying form also identifies IR45. These documents do not establish FDA receipt time.",
            "We found no replacement table or explicit FDA acknowledgement of the dose-two discrepancy in the records examined. Later requests 46–49 addressed the lot release protocol, severe fatigue and joint pain, delayed injection site reactions and labeling. This cannot tell us what reviewers knew or why records were absent.",
            "The 13,123-page periodic safety report mentions all three requested terms on 71 pages. None of those pages also mentions P301, placebo, Part A or 28 days. Five pages mention P301 alongside at least one requested term. They do not supply a replacement dose-two table. The recipient labeling mentions chest pain as a warning symptom.",
            "Later records address a periodic safety update, dermatographism and hepatitis. The released index contains no sequences 54 or 56. Gaps in public numbering do not identify the contents of any absent files.",
        ],
        "methods": [
            "Scan all ZIP member names, then verify selected PDFs and DOCX files against their archive sizes and CRCs. Check every indexed FDA BLA record dated 13 January through 25 March 2022, all 44 indexed files in the available sequences 46–57, the regulatory summary and approval letter.",
            "Search extractable text for IR45, information request 45, sequence or amendment 46, chest pain, chest discomfort and myocardial infarction. Include infarction, heart attack and common MI abbreviations. Check correction, replacement and revision wording in context. Review the later requests and covers for changes of subject. Count files, including attachments, rather than independent exchanges.",
            "As a supplemental check outside this script, we ran optical character recognition on 43 pages, covering sparse pages in the initial correspondence review and the full IR49 attachment. The additional search found no new reference. The hit lists use embedded text. Count pages for PDFs only. Read DOCX paragraphs, headers, footers, comments and tracked deletions from the document XML.",
            "Check the FDA BLA and EUA Box listings separately by filename. These listings can overlap the ZIP releases. Archive publication dates differ from submission dates.",
        ],
        "limits": [
            "This is a search of public releases. Internal communications, redactions and records outside the releases remain unknown. Text extraction can miss scanned or garbled material. A sparse page has fewer than 160 normalized characters.",
            "This correspondence search does not validate the safety report’s clinical data. Search results count pages with matching text. A single event can appear repeatedly. Promotional sequences 5001–5010 and other FDA Box files were not searched in full. The clinical review is assessed separately.",
        ],
        "sources": [
            {
                "title": title,
                "url": url
                if url.startswith("https://")
                else "https://drive.google.com/file/d/" + url + "/view",
            }
            for title, url in SOURCES
        ],
        "sha256": dict(sorted(hashes.items())),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    print(json.dumps(build(args.folder, args.fetch), ensure_ascii=False, indent=2))
