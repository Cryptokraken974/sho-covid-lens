"""Recheck selected UK and French estimates against frozen PDFs with Poppler.
These are layout-specific checks, for the editions recorded in index.json.
"""

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/outcomes"
RAW = ROOT / "data/raw/outcomes"


def pages(file):
    return (
        subprocess.check_output(
            ["pdftotext", "-layout", RAW / file, "-"], text=True, stderr=subprocess.PIPE
        )
        .replace("−", "-")
        .replace("\xad", "")
        .replace("\x07", "")
        .split("\f")
    )


def check(condition, key):
    if not condition:
        raise ValueError(f"Check failed for {key}")


def verify_english():
    paper = pages("effectiveness-andrews.pdf")
    appendix = pages("effectiveness-andrews-sup.pdf")
    estimates = {
        e["id"]: e
        for e in json.loads((OUT / "effectiveness.json").read_text())["estimates"]
    }

    # Read each dose block up to the next booster. PDF pp. 6–7 and 10–11.
    def dose_blocks(start):
        pieces = re.split(
            r"^\s*Dose 1\s*$",
            "\n".join(paper[start - 1 : start + 1]),
            flags=re.MULTILINE,
        )
        check(len(pieces) == 4, start)
        for block in pieces[1:]:
            rows = []
            for line in block.split("Booster dose")[0].splitlines():
                if " wk " not in line:
                    continue
                interval, cols = line.strip().split(" wk ", 1)
                if start == 6:
                    cols = re.sub(r"\([^)]*\)", "", cols)
                rows.append(
                    (interval, re.findall(r"-?\d+(?:\.\d+)?", cols.replace(",", "")))
                )
            yield rows

    # S2 labels its first included interval 2-5 weeks, although Table 3 gives 2–4.
    model_rows = [
        line
        for page in appendix[3:5]
        for line in page.splitlines()
        if "weeks" in line and len(re.findall(r"\d+\.\d+", line)) == 6
    ]
    groups = [
        model_rows[i : i + 6]
        for i, line in enumerate(model_rows)
        if "2-5 weeks" in line
    ]
    check(len(groups) == 3, "S2")
    disputed = []
    results = []
    for product, t2, t3, model in zip(
        ["az", "pfizer", "moderna"],
        dose_blocks(6),
        dose_blocks(10),
        groups,
        strict=True,
    ):
        check((len(t2), len(t3)) == (9, 8), (product, len(t2), len(t3)))
        for (window, c), (w, d) in zip(t2[:2], t3[:2], strict=True):
            check(
                window == w and c[1] == d[0] and c[3] == d[-4 if len(d) == 9 else -1],
                window,
            )
            if c[2] != d[1]:
                disputed.append((product, w, int(c[2]), int(d[1])))
        for t, (window, c), (w, d), line in zip(
            [2, 5, 10, 15, 20, 25], t2[3:], t3[2:], model, strict=True
        ):
            check(window == w and [d[0], d[1], d[5]] == c[1:], (product, t))
            check(int(c[0]) == sum(map(int, c[1:])), (product, t, "arm counts"))
            odds = list(map(float, re.findall(r"\d+\.\d+", line)))
            for variant, offset, j in [("delta", 2, 3), ("omicron", 6, 0)]:
                key = f"effectiveness-eng-{product}-{variant}-{t}"
                e = estimates[key]
                check(
                    e["window"].split()[0] == w
                    and [e["value"], e["low"], e["high"]]
                    == list(map(float, d[offset : offset + 3])),
                    key,
                )
                # OR rounded to 0.01 and VE to 0.1 percentage points.
                delta = abs(e["value"] - 100 * (1 - odds[j]))
                check(delta <= 0.550001, key)
                results.append(delta)
    check(
        disputed == [("pfizer", "0–3", 944, 5381), ("pfizer", "≥4", 5381, 466)],
        disputed,
    )
    print("Andrews dose 1 discrepancies (Table 2 vs Table 3)", disputed)
    print(
        "Dose 2 checks",
        len(results),
        "maximum S2 rounding difference",
        round(max(results), 2),
        "percentage points",
    )


def verify_severe():
    data = json.loads((OUT / "severe.json").read_text())
    text = {s["id"]: pages(s["file"]) for s in data["sources"]}
    for row in data["estimates"]:
        ref = row["refs"][-1]

        def norm(v):
            return (
                re.sub(r"[\s,%]+", "", v)
                .replace("–", "-")
                .replace("—", "-")
                .replace("to", "-")
            )

        s = norm(text[ref["id"]][ref["page"] - 1])
        if row["location"] == "France":
            a = re.search(
                r"([\d,]+) vs ([\d,]+) events in ([\d,]+) per group", row["design"]
            )
            v, c, n = [int(x.replace(",", "")) for x in a.groups()]
            if n == 64274:
                s = norm(text[ref["id"]][16]) + s
            ci = f"{row['value']}({row['low']}-{row['high']})"
            check(
                f"{v}/{n}" in s
                and f"{c}/{n}" in s
                and s.index(ci, s.index(f"{v}/{n}")) - s.index(f"{v}/{n}") < 100,
                row["id"],
            )
        else:
            nums = re.findall(r"[0-9][0-9,]*", row["design"])
            v, c = [int(x.replace(",", "")) for x in nums[-2:]]
            ci = f"{v}{c}{row['value']:.1f}({row['low']:.1f}-{row['high']:.1f})"
            check(ci in s, row["id"])
    print("French and UK severe-outcome table checks", len(data["estimates"]))


if __name__ == "__main__":
    verify_english()
    verify_severe()
