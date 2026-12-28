"""Collect bounded, edition-matched raster figures from the PMC Open Data bucket."""

import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from . import archive, extract, transport
from .synthesis import now

HOST = "https://pmc-oa-opendata.s3.amazonaws.com/"
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_().-]{0,156}\.(?:png|jpe?g)", re.I)
MAX_FILES = 12


def references(doc, raw):
    root = extract.parse_xml(raw)
    articles = list(root.iter("article"))
    if len(articles) != 1:
        return []
    article = articles[0]
    # A repeated ID may agree. A conflicting edition or source ID must leave
    # every figure unlinked, even if the last ID happens to match this paper.
    ids = {}
    for node in article.findall("front/article-meta/article-id"):
        ids.setdefault(node.get("pub-id-type"), set()).add(extract.plain_text(node))
    editions = ids.get("pmcid-ver", set())
    key = next(iter(editions)) if len(editions) == 1 else ""
    pmc_ids = ids.get("pmcid", set()) | ids.get("pmc", set())
    good = (
        re.fullmatch(r"PMC[0-9]+\.[1-9][0-9]*", key)
        and key.split(".")[0] == doc["pmcid"]
        and all("PMC" + value.upper().removeprefix("PMC") == doc["pmcid"] for value in pmc_ids)
        and ids.get("pmid", set()) <= {doc["id"]}
    )
    found = []
    for i, fig in enumerate(article.iter("fig"), 1):
        label = extract.plain_text(fig.find("label")) or f"Figure {i}"
        caption = extract.plain_text(fig.find("caption"))[:360]
        graphics = list(fig.findall(".//graphic"))
        for g in graphics or [None]:
            name = (g.get(extract._HREF) or g.get("href") or "") if g is not None else ""
            url = HOST + key + "/" + name if good and NAME.fullmatch(name) else ""
            found.append(
                dict(
                    id=doc["id"],
                    revision=doc["revision"],
                    label=label[:130],
                    caption=caption,
                    filename=name[:180],
                    url=url,
                    hash="",
                    captured="",
                    size=0,
                )
            )
    return found


def catalog(doc, raw):
    refs = references(doc, raw)
    with archive.connection() as db:
        records = {
            row["filename"]: row
            for row in db.execute(
                """SELECT f.*,length(o.payload) size
            FROM forensic_media f JOIN objects o ON o.hash=f.hash WHERE f.key=? AND f.revision=?""",
                (doc["id"], doc["revision"]),
            )
        }
    for ref in refs:
        saved = records.get(ref["filename"])
        if ref["url"] and saved and saved["url"] == ref["url"]:
            ref.update(hash=saved["hash"], captured=saved["captured"], size=saved["size"])
    return refs


def kind(raw):
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    raise ValueError("PMC did not supply a supported raster figure.")


def image(key):
    with archive.connection() as db:
        row = db.execute(
            """SELECT payload FROM objects o JOIN forensic_media f ON o.hash=f.hash
            WHERE o.hash=? LIMIT 1""",
            (key,),
        ).fetchone()
    if not row or sha256(row["payload"]).hexdigest() != key:
        raise ValueError("The archived figure could not be verified.")
    raw = row["payload"]
    return dict(mime=kind(raw), data=base64.b64encode(raw).decode("ascii"))


def invoke(mode, inputs):
    # No names or paths from providers or the browser reach the filesystem.
    try:
        node = shutil.which("node")
        if not node:
            raise OSError()
        out = subprocess.run(
            [node, "--experimental-strip-types", "--max-old-space-size=384", "figures.mjs", mode],
            cwd=Path(__file__).parent,
            env={},
            timeout=45 if mode == "scan" else 9,
            input=archive.encode(inputs).encode(),
            capture_output=True,
            check=True,
        )
        return json.loads(out.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        raise ValueError(
            "Figure decoding or analysis failed. Verify the file and Node installation."
        ) from e


def collect(key, revision, filename):
    if not NAME.fullmatch(filename):
        raise ValueError("Select an available figure.")
    doc = archive.detail(key, revision)
    raw = archive.raw_object(key, revision, "article")
    ref = next((x for x in catalog(doc, raw) if x["filename"] == filename and x["url"]), None)
    if not ref:
        raise ValueError("The selected paper does not list this versioned figure.")
    if ref["hash"]:
        image(ref["hash"])
        return dict(ok=True)
    data = transport.fetch(ref["url"])
    kind(data)
    if len(data) > 4 * 1024 * 1024:
        raise ValueError("Figure is larger than 4 MiB.")
    invoke("validate", [base64.b64encode(data).decode("ascii")])
    digest = sha256(data).hexdigest()
    with archive.connection() as db:
        db.execute("INSERT INTO objects VALUES(?,?) ON CONFLICT(hash) DO NOTHING", (digest, data))
        db.execute(
            """INSERT INTO forensic_media VALUES (?,?,?,?,?,?)
          ON CONFLICT(key,revision,filename) DO NOTHING""",
            (key, revision, filename, ref["url"], digest, now()),
        )
        saved = db.execute(
            "SELECT hash FROM forensic_media WHERE key=? AND revision=? AND filename=?",
            (key, revision, filename),
        ).fetchone()
        if saved["hash"] != digest:
            raise ValueError("A different version of this figure was already saved.")
    return dict(ok=True)


def scan(refs):
    saved = [r for r in refs if r["hash"]]
    inputs = saved[:MAX_FILES]
    result = dict(checked=0, limited=len(saved) > len(inputs), findings=[], scanned=0, decoder="")
    if not inputs:
        return result
    output = invoke("scan", [image(r["hash"])["data"] for r in inputs])
    result.update(
        scanned=len(inputs),
        checked=output["checked"],
        limited=result["limited"] or output["limited"],
        decoder=output["decoder"],
    )
    for item in output["findings"]:
        evidence = []
        for box in item["evidence"]:
            index = box["index"]
            ref = inputs[index]
            evidence.append(
                dict(
                    id=ref["id"],
                    revision=ref["revision"],
                    locator=ref["label"] + " · " + ref["filename"],
                    text=box["text"],
                    image=ref["hash"],
                    box={k: box[k] for k in ("x", "y", "width", "height")},
                    **output["dimensions"][index],
                )
            )
        result["findings"].append(dict(item, evidence=evidence))
    return result


def main():
    failed = False
    for doc in archive.listing():
        if doc["coverage"] != "full_text" or doc["status"] not in (
            "indexed",
            "updated",
            "retracted",
        ):
            continue
        key, revision = doc["id"], doc["revision"]
        for ref in catalog(doc, archive.raw_object(key, revision, "article")):
            if not ref["url"] or ref["hash"]:
                continue
            try:
                collect(key, revision, ref["filename"])
                print("Saved", key, ref["filename"], flush=True)
            except ValueError as e:
                print("Unavailable", key, ref["filename"], str(e), flush=True)
                failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
