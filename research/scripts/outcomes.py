"""Cross-check extractions and create the Phase 2 manifest.
Only the offline curator needs originals. App builds use frozen JSON.
"""

import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/outcomes"
RAW = ROOT / "data/raw"
GROUPS = ["effectiveness", "pcr", "severe", "safety"]
TRIALS = {
    "pfizer": (
        "pfizer-primary",
        "pfizer-brief",
        90.3,
        97.6,
        "95% credible interval",
        "≥7 days · no evidence of prior infection, age ≥16",
        "pfizer-label",
        ("warning-mrna",),
    ),
    "moderna": (
        "moderna-primary",
        "moderna-brief",
        89.3,
        96.8,
        "95% CI",
        "≥14 days · baseline negative, age ≥18",
        "moderna-label",
        ("warning-moderna", "warning-mrna"),
    ),
    "az": (
        "az-oxford-interim",
        "az-oxford",
        54.8,
        80.6,
        "95.8% CI",
        ">14 days · baseline negative, adults, two schedules pooled",
        "az-tts",
        ("az-safety", "az-ema-tts"),
    ),
}


def read(folder, name):
    return json.loads((folder / (name + ".json")).read_text())


def arms(e):
    m = re.search(r"([\d,]+) vs ([\d,]+) events in ([\d,]+) per group", e["design"])
    if not m:
        raise ValueError(e["id"])
    return [int(i.replace(",", "")) for i in m.groups()]


def assemble():
    sources = []
    estimates = {}
    findings = []
    for group in GROUPS:
        d = read(OUT, group)
        sources.extend(d["sources"])
        for item in d["estimates"]:
            if (
                item["id"] in estimates
                or not item["refs"]
                or (
                    item["low"] is not None
                    and not item["low"] <= item["value"] <= item["high"]
                )
            ):
                raise ValueError(item)
            estimates[item["id"]] = item
        findings.extend(d["findings"])
    ons = read(OUT, "ons")
    sources.extend(ons["sources"])
    phase1 = [
        read(ROOT / "data/dossiers", name)
        for name in ("pfizer", "moderna", "az", "registry")
    ]
    earlier = {f["id"]: f for d in phase1 for f in d["findings"]}
    docs = {s["id"]: s for d in phase1 for s in d["sources"]}
    trials = []
    keys = set()
    france = {}
    for product, (
        id_,
        ref,
        low,
        high,
        level,
        window,
        warning,
        safety,
    ) in TRIALS.items():
        f = earlier[id_]
        keys.update([ref, *safety])
        c = f["calc"]
        v, k = c["cases"]
        n, m = c["base"]
        result = 100 * (1 - (v / n) / (k / m))
        if abs(result - c["reported"]) > 0.05:
            raise ValueError(id_)
        trials.append(
            {
                "product": product,
                "id": id_,
                "calc": c,
                "low": low,
                "high": high,
                "level": level,
                "window": window,
                "refs": [r for r in f["refs"] if r["id"] == ref],
                "warning": warning,
                "warningText": earlier[warning]["summary"],
                "safetyRefs": [
                    r for r in earlier[warning]["refs"] if r["id"] in safety
                ],
            }
        )
        # Matched arms, vaccinated first. One endpoint at a time, no pooling.
        fr = {
            k: arms(estimates[f"severe-fr-{k}-{product}"]) for k in ("admit", "death")
        }
        age = [
            arms(e)
            for k, e in estimates.items()
            if k.startswith("severe-fr-age") and k.endswith("-" + product)
        ]
        fr["ageSum"] = [sum(column) for column in zip(*age)]
        fr["gap"] = [x - y for x, y in zip(fr["admit"], fr["ageSum"])]
        france[product] = fr
    for key in sorted(keys):
        sources.append({**docs[key], "phase1": True})
    lookup = {s["id"]: s for s in sources}
    if len(lookup) != len(sources):
        raise ValueError("Duplicate source ID")
    for item in [*estimates.values(), *findings, *trials]:
        if (
            not item["refs"]
            or any(
                r["id"] not in lookup for r in item["refs"] + item.get("safetyRefs", [])
            )
            or any(k not in estimates for k in item.get("estimateIds", []))
        ):
            raise ValueError(item["id"])
    for s in sources:
        name = s["file"]
        if Path(name).name != name or not s["url"].startswith("https://"):
            raise ValueError(name)
        raw = (
            RAW / ("dossiers" if s.get("phase1") else "outcomes") / name
        ).read_bytes()
        if len(raw) < 1000 or (name.endswith(".pdf") and not raw.startswith(b"%PDF-")):
            raise ValueError(name)
        digest = hashlib.sha256(raw).hexdigest()
        if s.get("sha256", digest) != digest:
            raise ValueError(name)
        s.update(sha256=digest, bytes=len(raw))
    return {
        "snapshot": "2026-12-27",
        "sources": sources,
        "trials": trials,
        "france": france,
        "counts": {
            "studies": len({e["study"] for e in estimates.values()}),
            "estimates": len(estimates),
            "findings": len(findings),
        },
    }


if __name__ == "__main__":
    index = assemble()
    path = OUT / "index.json"
    if "--refresh" in sys.argv:
        path.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n")
    elif json.loads(path.read_text()) != index:
        sys.exit("Snapshot differs. Inspect the sources before refreshing.")
    print(index["counts"], len(index["sources"]), "source snapshots")
    if "--archive" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--archive") + 1])
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for s in index["sources"]:
                folder = "dossiers" if s.get("phase1") else "outcomes"
                z.write(RAW / folder / s["file"], folder + "/" + s["file"])
            for name in [*GROUPS, "ons", "index"]:
                z.write(OUT / (name + ".json"), "data/" + name + ".json")
