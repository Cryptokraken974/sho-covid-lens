"""Offline screening of frozen public trial records. See docs/VACCINES.md."""

import html
import json
import re
import subprocess
import sys
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE / "data/raw/dossiers"
OUT = HERE / "data/dossiers"
TRIALS = {
    "NCT04368728": "pfizer",
    "NCT04470427": "moderna",
    "NCT04516746": "az",
    "NCT04324606": "az",
    "NCT04400838": "az",
    "NCT04444674": "az",
    "NCT04754594": "pfizer",
    "NCT04816643": "pfizer",
    "NCT04796896": "moderna",
    "NCT04649151": "moderna",
}
FRACTION = re.compile(
    r"(?<![./\d,])([0-9][\d,]*)\s*/\s*([0-9][\d,]*)\s*[\[(]\s*(<?)\s*(\d+(?:\.\d+)?)\s*(%?)\s*[\])]"
)


def document_text(path):
    body = path.read_text()
    clean = re.sub(
        r"<(script|style).*?</\1>", "", body, flags=re.DOTALL | re.IGNORECASE
    )
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", clean)).split())


def fraction_scan(pages):
    hits = Counter(total=0, positive=0)
    failures = []
    for page, body in enumerate(pages, 1):
        for m in FRACTION.finditer(body.replace("·", ".")):
            if not m[5] and ("\n" in m[0] or "." not in m[4]):
                continue
            n, d = [int(x.replace(",", "")) for x in m.groups()[:2]]
            p = Decimal(m[4])
            if not d:
                hits["skipped"] = hits.get("skipped", 0) + 1
                continue
            hits["total"] += 1
            hits["positive"] += int(n > 0)
            different = (
                n * 100 >= p * d
                if m[3]
                else abs(n * 100 - p * d)
                > Decimal("0.5").scaleb(p.as_tuple().exponent) * d
            )
            if n > d or different:
                failures.append(
                    {
                        "page": page,
                        "n": n,
                        "d": d,
                        "reported": m[3] + m[4],
                        "computed": round(n * 100 / d, 5),
                    }
                )
    return {**hits, "flags": failures}


def by_id(items):
    return {
        i["groupId"]: int(i["numSubjects"]) for i in items if i["numSubjects"].isdigit()
    }


def registry(d):
    r = d["resultsSection"]
    flow = r["participantFlowModule"]
    lines = []
    for period in flow["periods"]:
        m = {i["type"]: by_id(i["achievements"]) for i in period["milestones"]}
        drop = {v["type"]: by_id(v["reasons"]) for v in period["dropWithdraws"]}
        for g in flow["groups"]:
            key = g["id"]
            if m["STARTED"].get(key, 0) == 0:
                continue
            counts = [m[x][key] for x in ["STARTED", "COMPLETED", "NOT COMPLETED"]]
            reasons = {k: v[key] for k, v in drop.items() if v.get(key)}
            lines.append(
                {
                    "period": period["title"],
                    "group": key,
                    "label": g["title"],
                    "counts": counts,
                    "reasons": reasons,
                    "balanced": counts[0] == sum(counts[1:])
                    and counts[2] == sum(reasons.values()),
                }
            )
    ae = r["adverseEventsModule"]
    groups = {g["id"]: g for g in ae["eventGroups"]}
    stats = Counter()
    issues = []
    for group in groups.values():
        for t in ("deaths", "serious", "other"):
            n, b = group.get(t + "NumAffected"), group.get(t + "NumAtRisk")
            if n is not None and b is not None:
                stats["group"] += 1
                if not 0 <= n <= b:
                    issues.append([group["id"], t, n, b])
    for t in ("serious", "other"):
        for event in ae[t + "Events"]:
            for row in event["stats"]:
                g = groups[row["groupId"]]
                n, b, e = (
                    row.get("numAffected"),
                    row.get("numAtRisk"),
                    row.get("numEvents"),
                )
                if n is None or b is None:
                    stats["missing"] += 1
                    continue
                stats["rows"] += 1
                stats["positive"] += int(n > 0)
                if e is not None:
                    stats["events"] += 1
                if (
                    not 0 <= n <= b
                    or (e is not None and e < n)
                    or (b == g.get(t + "NumAtRisk") and n > g[t + "NumAffected"])
                ):
                    issues.append([row["groupId"], t, event["term"], n, b, e])
    outcomes = 0
    for v in r["outcomeMeasuresModule"]["outcomeMeasures"]:
        for c in v.get("classes", []):
            for a in c.get("categories", []):
                for val in a.get("measurements", []):
                    try:
                        lo, mid, hi = map(
                            Decimal,
                            [val[k] for k in ("lowerLimit", "value", "upperLimit")],
                        )
                    except (ArithmeticError, KeyError, TypeError):
                        continue
                    if not all(x.is_finite() for x in (lo, mid, hi)):
                        continue
                    outcomes += 1
                    if not lo <= mid <= hi:
                        issues.append(
                            [
                                v["title"][:45],
                                val["groupId"],
                                *[str(x) for x in (lo, mid, hi)],
                            ]
                        )
    return {"flow": lines, "stats": dict(stats), "flags": issues, "intervals": outcomes}


def eu_rows(s):
    row = s.split("number of deaths (all causes) ", 1)[1].split(
        " number of deaths resulting", 1
    )[0]
    return [int(i) for i in row.split()]


def screen(paths, preview=None):
    import numpy as np
    import pypdfium2 as pdf
    from PIL import Image, ImageOps

    images = {}
    metrics = {}
    for path in sorted(paths):
        file = path.name
        meta = metrics[file] = {
            "sha256": sha256(path.read_bytes()).hexdigest(),
            "bytes": path.stat().st_size,
        }
        if path.suffix == ".html" and file.startswith("eu-"):
            s = document_text(path)
            meta.update(fractions=fraction_scan([s]), deaths=eu_rows(s))
        if path.suffix == ".json" and path.stem in TRIALS:
            d = json.loads(path.read_text())
            assert d["protocolSection"]["identificationModule"]["nctId"] == path.stem
            if "resultsSection" in d:
                meta["registry"] = registry(d)
        if path.suffix != ".pdf":
            continue
        pages = (
            subprocess.check_output(
                ["pdftotext", "-layout", str(path), "-"], stderr=subprocess.DEVNULL
            )
            .decode()
            .removesuffix("\f")
            .split("\f")
        )
        doc = pdf.PdfDocument(path)
        assert len(doc) == len(pages)
        meta.update(
            pages=len(pages),
            fractions=fraction_scan(pages),
            embedded=0,
            screened=0,
            errors=0,
        )
        for i, page in enumerate(doc, 1):
            for n, obj in enumerate(
                page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE]), 1
            ):
                meta["embedded"] += 1
                w, h = obj.get_px_size()
                if min(w, h) < 100 or w * h < 40000 or w * h > 24000000:
                    continue
                try:
                    bmp = obj.get_bitmap()
                    im = bmp.to_pil().convert("RGB")
                    bmp.close()
                except (pdf.PdfiumError, OSError, ValueError):
                    meta["errors"] += 1
                    continue
                raw = im.tobytes()
                digest = sha256(f"{w},{h}:".encode() + raw).hexdigest()
                if digest not in images:
                    im.thumbnail((300, 300))
                    images[digest] = {"w": w, "h": h, "im": im, "uses": []}
                images[digest]["uses"].append([file, i, n])
                meta["screened"] += 1
            page.close()
        doc.close()
    # Full-frame matching. A strict limit on mean pixel error in addition to
    # correlation prevents two different sparse charts passing on layout alone.
    samples = []
    repeats = []
    for key, v in images.items():
        basic = {"hash": key, "uses": v["uses"], "dimensions": [v["w"], v["h"]]}
        if len(v["uses"]) > 1:
            repeats.append(basic)
        gray = np.asarray(v["im"].convert("L").resize((96, 96)), dtype=np.float32)
        if gray.std() < 12:
            continue
        samples.append((key, gray, v["w"] / v["h"]))
    near = []
    for i, (key, x, ar) in enumerate(samples):
        for k, y, br in samples[:i]:
            best = None
            for turn in range(4):
                if abs(ar / (1 / br if turn % 2 else br) - 1) > 0.035:
                    continue
                yy = np.rot90(y, turn)
                for flip, target in enumerate((yy, np.fliplr(yy))):
                    diff = x - target
                    if np.abs(diff).mean() > 3:
                        continue
                    score = float(np.corrcoef(x.ravel(), target.ravel())[0, 1])
                    if score >= 0.985 and (not best or score > best[0]):
                        best = (score, turn * 90, flip)
            if best:
                near.append(
                    {
                        "a": images[key]["uses"][0],
                        "b": images[k]["uses"][0],
                        "score": round(best[0], 5),
                        "turn": best[1],
                        "flip": bool(best[2]),
                    }
                )
    if preview:
        from PIL import ImageDraw

        for offset in range(0, len(repeats) + len(near), 24):
            rows = [(v["uses"][0], v["uses"][1]) for v in repeats] + [
                (v["a"], v["b"]) for v in near
            ]
            index = {tuple(u): v["im"] for v in images.values() for u in v["uses"]}
            sheet = Image.new("RGB", (1400, 8 * 138), "white")
            draw = ImageDraw.Draw(sheet)
            for i, pair in enumerate(rows[offset : offset + 24]):
                x, y = i % 3 * 462, i // 3 * 138
                draw.text(
                    (x, y),
                    str(i + offset) + " " + str(pair[0][:2]) + " " + str(pair[1][:2]),
                    fill="black",
                )
                for j, u in enumerate(pair):
                    sheet.paste(
                        ImageOps.contain(index[tuple(u)], (219, 114)),
                        (x + 230 * j, y + 16),
                    )
            sheet.save(Path(preview) / f"contact{offset}.png")
    return {
        "files": metrics,
        "rasters": {
            "unique": len(images),
            "textured": len(samples),
            "exact": repeats,
            "near": near,
        },
    }


if __name__ == "__main__":
    scans = screen(
        [
            f
            for f in ROOT.iterdir()
            if f.suffix in {".pdf", ".html", ".json", ".zip", ".xml"}
        ],
        sys.argv[1] if len(sys.argv) > 1 else None,
    )
    (OUT / "scan.json").write_text(
        json.dumps(scans, ensure_ascii=False, indent=2) + "\n"
    )
    for f, m in scans["files"].items():
        if "fractions" in m:
            x = m["fractions"]
            if x["total"]:
                print(f, x["total"], len(x["flags"]), x["flags"][:2])
        if "registry" in m:
            x = m["registry"]
            print(
                f,
                x["stats"],
                x["intervals"],
                [z["group"] for z in x["flow"] if not z["balanced"]],
                len(x["flags"]),
                x["flags"][:2],
            )
    x = scans["rasters"]
    print("Images", x["unique"], x["textured"], len(x["exact"]), len(x["near"]))
