"""Collect registered study protocols and statistical analysis plans, keeping PDF page addresses."""

from datetime import datetime, timezone
from hashlib import sha256
import json
import re
import shutil
import subprocess
import tempfile

from . import archive, transport

NAME = re.compile(r"(?:Prot|SAP|Prot_SAP)_[0-9]{3}\.pdf")
TOPICS = {
    "outcome": r"primary (?:efficacy )?(?:end ?point|outcome)|primary analysis",
    "masking": r"unblind|unmask|blind(?:ed|ing)|masking|open.label",
    "exclusions": r"exclusion criteria|excluded from|withdrawal|exclude[d]? participants",
    "population": r"intention.to.treat|intent.to.treat|analysis (?:set|population)|missing data|imputation",
    "changes": r"protocol version,? date|history of (?:changes|amendments)|change[s]? (?:to|in) (?:the )?primary|amendment history",
}


def documents(key, revision):
    if not re.fullmatch(r"NCT[0-9]{8}", key):
        raise ValueError("Choose a trial registration.")
    study = json.loads(archive.raw_object(key, revision, "registry"))
    if study["protocolSection"]["identificationModule"]["nctId"] != key:
        raise ValueError("The study identifier does not match the stored file.")
    docs = study.get("documentSection", {}).get("largeDocumentModule", {}).get("largeDocs", [])
    results = {}
    for d in docs:
        name = d.get("filename", "")
        if (
            not (d.get("hasProtocol") is True or d.get("hasSap") is True)
            or not isinstance(name, str)
            or not NAME.fullmatch(name)
        ):
            continue
        if (
            type(d.get("size", 0)) is not int
            or d.get("size", 0) < 0
            or not all(isinstance(d.get(f, ""), str) for f in ("label", "date", "uploadDate"))
        ):
            raise ValueError("Invalid protocol metadata in registry.")
        if name in results:
            raise ValueError("Ambiguous registry document filename.")
        results[name] = {
            "filename": name,
            "label": d.get("label") or name,
            "date": d.get("date", ""),
            "uploaded": d.get("uploadDate", ""),
            "bytes": d.get("size", 0),
            "url": f"https://cdn.clinicaltrials.gov/large-docs/{key[-2:]}/{key}/{name}",
        }
    return results


def _extract(raw):
    binary = shutil.which("pdftotext")
    if not binary:
        raise ValueError("Install Poppler (pdftotext) to extract protocol pages.")
    try:
        version = (
            subprocess.run([binary, "-v"], capture_output=True, timeout=4, check=True)
            .stderr.decode("utf8", "replace")
            .splitlines()[0]
        )
        with tempfile.TemporaryFile() as output:
            subprocess.run(
                [binary, "-layout", "-enc", "UTF-8", "-", "-"],
                input=raw,
                stdout=output,
                stderr=subprocess.DEVNULL,
                timeout=25,
                check=True,
            )
            if output.tell() > 8 * 1024 * 1024:
                raise ValueError("Protocol text exceeds the 8 MiB limit.")
            output.seek(0)
            pages = output.read().decode("utf8").removesuffix("\f").split("\f")
    except (OSError, subprocess.SubprocessError, UnicodeError, IndexError) as exc:
        raise ValueError("Poppler could not extract this PDF. Inspect the provider file.") from exc
    return version, [page.strip() for page in pages]


def collect(key, revision, name):
    info = documents(key, revision).get(name)
    if not info:
        raise ValueError(
            "Only protocols and plans listed on this registry version can be collected."
        )
    with archive.connection() as db:
        if db.execute(
            "SELECT 1 FROM study_plans WHERE key=? AND revision=? AND filename=?",
            (key, revision, name),
        ).fetchone():
            return
    if info["bytes"] > transport.LIMIT:
        raise ValueError("The listed PDF exceeds the 12 MiB limit.")
    raw = transport.fetch(info["url"])
    if not raw.startswith(b"%PDF-") or (info["bytes"] and len(raw) != info["bytes"]):
        raise ValueError("The returned PDF does not match the registry file description.")
    extractor, pages = _extract(raw)
    digest = sha256(raw).hexdigest()
    text = archive.encode(pages)
    with archive.connection() as db:
        db.execute("INSERT OR IGNORE INTO objects VALUES (?,?)", (digest, raw))
        db.execute(
            "INSERT OR IGNORE INTO study_plans VALUES (?,?,?,?,?,?,?,?)",
            (
                key,
                revision,
                name,
                digest,
                datetime.now(timezone.utc).isoformat(),
                text,
                sha256(text.encode()).hexdigest(),
                extractor,
            ),
        )


def raw(key, revision, name):
    with archive.connection() as db:
        row = db.execute(
            """SELECT p.hash,o.payload FROM study_plans p JOIN objects o ON p.hash=o.hash
        WHERE key=? AND revision=? AND filename=?""",
            (key, revision, name),
        ).fetchone()
        if not row or sha256(row["payload"]).hexdigest() != row["hash"]:
            raise ValueError("Missing or damaged plan file.")
        return row["payload"]


def _passages(pages):
    for topic, pattern in TOPICS.items():
        matches = []
        for i, page in enumerate(pages, 1):
            flat = " ".join(page.split())
            hit = re.search(pattern, flat, re.I)
            if not hit:
                continue
            # Prefer relevant prose to a table of contents or signature page.
            start = max(0, hit.start() - 85)
            text = flat[start : hit.end() + 340]
            score = (
                0 if re.search(r"\.{3}|\bcontents\b", text, re.I) else 1,
                len(re.findall(pattern, text, re.I)),
            )
            matches.append((score, {"topic": topic, "page": i, "text": text}))
        for _, passage in sorted(matches, key=lambda item: item[0], reverse=True)[:3]:
            yield passage


def _endpoint_versions(pages):
    """Keep verbatim labels from unambiguous single-line rows in a dated endpoint table."""
    header = re.compile(r"Protocol Version,? +Date\s{2,}Primary (?:End ?point|Outcome)", re.I)
    row = re.compile(
        r"Protocol Version +(\d+(?:\.\d+)*)[,;] +([A-Za-z]+ +\d{1,2}, +\d{4})\s{2,}(\S.*)",
        re.I,
    )
    for number, page in enumerate(pages, 1):
        lines = page.splitlines()
        for i, line in enumerate(lines):
            if not header.fullmatch(line.strip()):
                continue
            found = {}
            for entry in lines[i + 1 :]:
                if not entry.strip():
                    break
                match = row.fullmatch(entry.strip())
                if not match or match[1] in found or not re.search(r"[a-z]", match[3], re.I):
                    found.clear()
                    break
                try:
                    date = datetime.strptime(match[2], "%B %d, %Y").date().isoformat()
                except ValueError:
                    found.clear()
                    break
                found[match[1]] = dict(page=number, version=match[1], date=date, endpoint=match[3])
            if len(found) >= 2:
                yield from found.values()
            break


def pages_of(row):
    if sha256(row["pages"].encode()).hexdigest() != row["text_hash"]:
        raise ValueError("Saved page text failed its integrity check.")
    return json.loads(row["pages"])


def listing(key, revision):
    docs = documents(key, revision)
    with archive.connection() as db:
        for name, doc in docs.items():
            row = db.execute(
                "SELECT * FROM study_plans WHERE key=? AND revision=? AND filename=?",
                (key, revision, name),
            ).fetchone()
            doc["saved"] = None
            if row:
                pages = pages_of(row)
                doc["saved"] = {k: row[k] for k in ("hash", "text_hash", "captured", "extractor")}
                doc["saved"].update(
                    pages=len(pages),
                    readable=sum(bool(page) for page in pages),
                    passages=list(_passages(pages)),
                    versions=list(_endpoint_versions(pages)),
                )
    return list(docs.values())


def read(key, revision, name):
    with archive.connection() as db:
        row = db.execute(
            "SELECT * FROM study_plans WHERE key=? AND revision=? AND filename=?",
            (key, revision, name),
        ).fetchone()
        if not row:
            raise ValueError("Collect this document first.")
        return {"pages": pages_of(row), "hash": row["hash"]}


if __name__ == "__main__":
    import sys

    failed = 0
    for doc in archive.listing():
        if doc["coverage"] != "registry" or (len(sys.argv) > 1 and doc["id"] not in sys.argv[1:]):
            continue
        for name in documents(doc["id"], doc["revision"]):
            try:
                collect(doc["id"], doc["revision"], name)
                print(
                    doc["id"],
                    name,
                    len(read(doc["id"], doc["revision"], name)["pages"]),
                    "pages",
                    flush=True,
                )
            except ValueError as exc:
                print(doc["id"], name, str(exc), file=sys.stderr)
                failed = 1
    sys.exit(failed)
