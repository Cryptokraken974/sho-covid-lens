"""Check whether the six P301 reaction subfiles repeat rows of three full datasets.

From research run python -m scripts.moderna_partitions INPUTS. The full XPT and
both original split files for each release must be available as owner-only files.
The original headers and 80-byte alignment matter. Outputs contain no rows.
"""

import argparse
import hashlib
import json
import struct
from pathlib import Path

import numpy as np
from scripts.trial_outcomes import ROOT, sha


def layout(header):
    offset = header.index(b"HEADER RECORD*******NAMESTR") + 80
    end = header.index(b"HEADER RECORD*******OBS")
    fields = [
        struct.unpack(">HHHH8s", header[i : i + 16])
        for i in range(offset, end - 139, 140)
    ]
    names = [f[4].strip() for f in fields]
    i = names.index(b"PARCAT1")
    return (
        end + 80,
        sum(f[2] for f in fields),
        sum(f[2] for f in fields[:i]),
        fields[i][2],
        names,
    )


def verify(folder, edition, files):
    stem = "moderna-p301-" + edition.lower() + "-adar"
    groups = {stem + "1": b"LOCAL", stem + "2": b"SYSTEMIC"}
    paths = {}
    hashes = {}
    counts = {key: 0 for key in groups}
    schema = None
    for key in (stem, *groups):
        p = folder / (key + ".xpt")
        if p.stat().st_mode & 0o077 or sha(p) != files[key]["sha256"]:
            raise ValueError("Check file permissions and input version")
        paths[key] = p
        with p.open("rb") as source:
            block = source.read(64000)
        if schema is None:
            schema = layout(block)
        if layout(block) != schema:
            raise ValueError("Different file layouts")
        hashes[key] = hashlib.sha256(block[: schema[0]])
    first, width, offset, size, _ = schema
    remaining = files[stem]["report"]["rows"]
    with paths[stem].open("rb") as parent:
        parent.seek(first)
        while remaining:
            n = min(remaining, 16384)
            block = parent.read(n * width)
            if len(block) != n * width:
                raise ValueError("Incomplete XPT")
            categories = np.ndarray(
                (n,), dtype=f"S{size}", buffer=block, offset=offset, strides=(width,)
            )
            rows = np.frombuffer(block, dtype=f"V{width}", count=n)
            for key, category in groups.items():
                selected = rows[categories == category.ljust(size)]
                counts[key] += len(selected)
                hashes[key].update(selected)
            remaining -= n
        if parent.read() != b" " * ((-files[stem]["report"]["rows"] * width) % 80):
            raise ValueError("Unexpected trailing data")
    if sum(counts.values()) != files[stem]["report"]["rows"]:
        raise ValueError("Unassigned category")
    for key, count in counts.items():
        hashes[key].update(b" " * ((-count * width) % 80))
        if (
            count != files[key]["report"]["rows"]
            or hashes[key].hexdigest() != files[key]["sha256"]
        ):
            raise ValueError("Split digest mismatch")
    return {"edition": edition, "rows": sum(counts.values()), "verified": list(groups)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    folder = parser.parse_args().inputs
    entries = {r["id"]: r for r in json.loads((ROOT / "files.json").read_text())}
    print(
        json.dumps([verify(folder, e, entries) for e in ("S80", "S5", "S3")], indent=2)
    )
