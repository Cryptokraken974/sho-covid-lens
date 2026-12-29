"""Static, aggregate-only dashboard for the published numerical audit."""

import csv
import json
from html import escape as h
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1] / "research/data/synthetic"
TITLE = "Synthetic data checks"
SOURCES = json.loads((ROOT / "sources.json").read_text())
DATA = json.loads((ROOT / "results.json").read_text())
ROWS, CASE = DATA["sources"], DATA["case"]
A, B = CASE["blocks"]
MATCHED = A["equal"] + B["equal"]
N = A["n"] + B["n"]
CHECKED = sum(bool(r["checks"]) for r in ROWS.values())
PAPER = SOURCES[0]["url"]
PUBBUG = f"https://github.com/dnncha/pubbug/blob/{DATA['pin']}/data/workbook-observations.json#L1784-L1823"
GIT = "https://github.com/Cryptokraken974/sho-covid-lens/blob/main/research/"
SCENARIOS = ["All 300 rows", "Set aside 179 exact matches", "Set aside both blocks"]
NOTES = [
    "The released workbook reproduces the four counts in Table 5. This is a crude association.",
    "This keeps the 12 mismatches. Selection depends on the albumin value, so the remaining groups are not comparable samples.",
    "Only 31 of 222 rows without cardiovascular involvement remain. This is a sensitivity check on a selected subset.",
]


def total(key):
    return sum(row[key] for row in ROWS.values())


def link(url, label):
    u = urlparse(url)
    if u.scheme != "https" or not u.hostname or u.username:
        raise ValueError("Check external source")
    return (
        f'<a href="{h(url)}" target="_blank" rel="noopener noreferrer">{h(label)} ↗</a>'
    )


def strip(value, n, tone="mint"):
    return f"""<svg aria-hidden="true" class="sn-bar {tone}" viewBox="0 0 1000 16" preserveAspectRatio="none">
<rect width="1000" height="16"/><rect width="{1000 * value / n:.4f}" height="16"/></svg>"""


def block_plot(block):
    n, count = block["n"], block["equal"]
    # A tally only. No patient order, residual series or subject data.
    squares = "".join(
        f'<rect x="{(i % 49) * 10}" y="{(i // 49) * 10}" width="7.5" height="7.5" rx="1.8" fill="{colour}"/>'
        for i in range(n)
        for colour in ["#8bf0cb" if i < count else "#ffb98a"]
    )
    return f"""<div class="sn-block"><p>Rows {block["start"]}–{block["end"]}<b>{count} / {n} exact</b></p>
<svg aria-hidden="true" viewBox="0 0 490 {10 * ((n + 48) // 49)}">{squares}</svg></div>"""


def block_rule(b):
    correlation = next(row["r"] for row in b["comparisons"] if row["seed"] == 42)
    return f"""<p><b>AZ{b["start"]}–AZ{b["end"]}</b> · Draws {b["offset"] + 1}–{b["offset"] + b["n"]}<br>
<code>{b["intercept"]} + {b["slope"]} × draw</code> · r = {correlation:.4f} before rounding. Largest difference after rounding {b["max_error"]:g}.</p>"""


def seed_chart():
    controls = CASE["controls"]
    best = max(v for s, v in controls.items() if s != "42")
    options = "".join(
        f'<option value="{s}" data-count="{v}" {"selected" if s == "65" else ""}>Seed {s} · {v} matches</option>'
        for s, v in controls.items()
        if s != "42"
    )
    return f"""<article class="sn-card" id="replay">
<span class="sn-label">01 / Check the sequence</span>
<h2>How unusual is seed 42?</h2>
<p>A seed fixes the sequence a library produces. We changed only the seed and counted exact matches after rounding.</p>
<div class="sn-pair"><p>NumPy · Seed 42 <b>{MATCHED} / {N}</b></p>{strip(MATCHED, N)}
<div aria-live="polite"><p><span id="sn-other">Seed 65</span> <b id="sn-equal">{best} / {N}</b></p>
{strip(best, N, "blue")}</div></div>
<label class="sn-field">Compare with another seed<select id="sn-seed">{options}</select></label>
<p class="sn-note">The best of {len(controls) - 1} other seeds matched {best} values. The rules were chosen after looking at the data. This comparison cannot give a probability of fraud.</p>
<details><summary>Inspect the calculation</summary>
<p>In Sheet1, AZ contains albumin. PubBug identified these two transformations of 195 uniform draws from NumPy RandomState(42). Skip the first four draws. Round each result to one decimal.</p>
{"".join(block_rule(b) for b in (A, B))}
<p>In the second block all {B["above"]} predictions above 5.2 were 0.2 higher than the recorded number. One other recorded value was 0.5 higher than predicted. All 12 still count as mismatches.</p>
<p>{link(PUBBUG, "Original PubBug lead")} · {link(GIT + "scripts/synthetic_audit.py", "Reproduction code")}</p></details>
</article>"""


def scenario(index, g):
    a, b, c, d = g["counts"]
    low, high = g["ci"]

    def bar(label, count, n, tone):
        return (
            f"<p>{label}<b>{count}/{n} · {count / n:.1%}</b></p>{strip(count, n, tone)}"
        )

    return f"""<div data-scenario="{g["id"]}"><strong class="sn-print">{SCENARIOS[index]}</strong>
<div class="sn-pair">{bar("With involvement", a, a + b, "mint")}{bar("Without involvement", c, c + d, "blue")}</div>
<p class="sn-ratio"><b>{g["odds"]:.2f}</b><span>Crude odds ratio · {g["n"]} rows<br>95% CI {low:.2f}–{high:.2f}</span></p><p class="sn-note">{NOTES[index]}</p></div>"""


def impact():
    choices = "".join(
        f'<option value="{g["id"]}">{SCENARIOS[i]}</option>'
        for i, g in enumerate(CASE["groups"])
    )
    return f"""<article class="sn-card" id="impact"><span class="sn-label">02 / Check the result</span>
<h2>Does the comparison change?</h2>
<p>Bars show the share with low albumin in each cardiovascular group. The 191 rows all come from the group without cardiovascular involvement.</p>
<label class="sn-field">Include in this comparison<select id="sn-group">{choices}</select></label>
<div aria-live="polite">{"".join(scenario(i, g) for i, g in enumerate(CASE["groups"]))}</div>
<details><summary>What the comparison can tell us</summary>
<p>Divide the odds of low albumin with cardiovascular involvement by the odds without. For all rows this gives (61/17) ÷ (68/154) = 8.13. Intervals use the standard log odds approximation.</p>
<p>Dropping every matching value removes 46 low and 133 normal results from one group. Dropping both blocks removes 46 low and 145 normal. These selected subsets cannot correct the study or establish causation.</p>
<p>{link("https://doi.org/10.1371/journal.pone.0313843.t005", "Published Table 5")} · <a href="impact.csv" download>Counts and estimates ↓</a></p>
</details></article>"""


def file_status(r):
    if r["flags"] or r["random_formulas"]:
        return "Review"
    return "No match" if r["checks"] else "Formula scan only"


def inventory_row(src):
    r = ROWS[src["id"]]
    state = file_status(r)
    formula_check = "Workbook formula test unavailable for this format."
    if r["sheets"]:
        formula_check = f"""{r["sheets"]} worksheets · {r["hidden"]} hidden · {r["formulas"]:,} formula cells · {r["random_formulas"]} direct random calls"""
    if not r["checks"]:
        formula_check += ". No eligible numeric sequence."
    if src["sha256"] != r["sha256"]:
        raise ValueError("Release changed")
    text = " · ".join([src["group"], src["format"].upper()])
    label = (
        "Trial record"
        if src["format"] in ("xpt", "jmp")
        else "Article"
        if src["id"] in ("misc", "ihu")
        else "Source"
    )
    extra = link(src["paper"], "Paper") if src.get("paper") else ""
    lead = '<a href="#finding">Inspect finding ↑</a>' if state == "Review" else ""
    return f"""<details class="sn-row" data-state="{state}" data-scope="{src["group"]}">
<summary><span><b>{h(src["title"])}</b><small>{text}</small></span><span>{r["prefixes"]:,}<small>Column starts</small></span><span>{r["windows"]:,}<small>32-row windows</small></span><b class="sn-status">{state}</b></summary>
<div><p>{h(src["description"])}</p><p>{r["values"]:,} numeric entries · {r["columns"]:,} numeric columns · {r["short"]} too short for the prefix test · {r["repetitive"]} with too few distinct values at the start</p>
<p>{formula_check}</p>
<p>{r["checks"]:,} sequence comparisons · {r["flags"]} flagged starts or windows</p>
<small>File SHA-256 · {r["sha256"]}</small>
<p class="sn-links">{link(src["url"], label)} {extra} {lead}</p></div></details>"""


def inventory():
    return f"""<section class="sn-card sn-files" id="coverage">
<span class="sn-label">03 / File coverage</span><h2>Which data did we check?</h2>
<p>{CHECKED} of {len(SOURCES)} files had eligible sequences. “No match” applies only to the tested numbers and settings. Multiple releases can contain the same people.</p>
<div class="sn-fields">
<label class="sn-field">Search files<input id="sn-find" type="search" placeholder="Study, file type or organisation"></label>
<label class="sn-field">Source group<select id="sn-scope"><option value="">All groups</option><option>Clinical</option><option>Research</option><option>Population</option></select></label>
<label class="sn-field">Result<select id="sn-status"><option value="">All results</option><option>Review</option><option>No match</option><option>Formula scan only</option></select></label>
<button type="button" id="sn-reset">Reset</button></div>
<div class="sn-links"><b id="sn-total" aria-live="polite">{len(SOURCES)} files</b><a href="coverage.csv" download>All file results ↓</a><a href="/covid19/papers/?report=synthetic#library">Browse sources →</a></div>
<div id="sn-rows">{"".join(inventory_row(src) for src in SOURCES)}</div>
<button id="sn-more" hidden>Show all files ↓</button></section>"""


def method():
    return f"""<section class="sn-card" id="method"><span class="sn-label">04 / Methods</span><h2>How the screen works</h2>
<p><b>Workbook formulas.</b> We found {total("random_formulas")} direct calls to RAND, RANDBETWEEN or RANDARRAY in {total("formulas"):,} formula cells across {total("sheets")} worksheets, including {total("hidden")} hidden sheets. We did not run formulas. Pasted values, macros and named functions can hide their origin.</p>
<p><b>Ordered numbers.</b> PubBug’s original column test uses up to 250 numeric values, with at least eight values and six distinct among the first 60. Our additional test slides a 32-row window with at least six distinct numbers down each column, stopping at gaps. Cached formula results are excluded. {total("prefixes"):,} column starts and {total("windows"):,} windows qualified.</p>
<p><b>Known generators.</b> {len(DATA["seeds"])} seeds, eight reference families and {sum(DATA["families"].values()):,} settings per comparison group. We test Python, NumPy, R and MATLAB-compatible sequences. Fits allow a positive scale and shift. The Pearson correlation cutoff is 0.9999 for 8–11 numbers and 0.999 for longer sequences.</p>
<p><b>Interpretation.</b> These {total("checks"):,} comparisons overlap. The automatic screen found {total("flags")} overlapping windows in AZ111–156. The first 250 numbers alone did not trigger a flag in this column. PubBug had already identified both blocks. Only the first block crossed the automatic threshold. Neither method identifies the software used with certainty. Sorting, other seeds, rounding, different distributions and missing records can defeat the screen.</p>
<p><b>What would resolve this?</b> Reconcile the original lab reports with the submitted data under appropriate access controls. Check how the low/normal categories were derived and request the code for any imputation or privacy transformations. Planned randomisation, simulation and data masking can be legitimate.</p>
<p class="sn-links">{link(GIT + "docs/SYNTHETIC.md", "Full method")} {link(PUBBUG, "PubBug evidence")} <a href="seeds.csv" download>Seed results ↓</a> <a href="results.json" download>Aggregate JSON ↓</a></p></section>"""


def page():
    if len(ROWS) != len(SOURCES) or sum(bool(r["flags"]) for r in ROWS.values()) != 1:
        raise ValueError("Review updated results before publishing")
    return f"""<div class="wrap sn">
<div class="sn-top"><div><p class="sn-label">Data integrity · 29 Dec 2026</p><h1>{TITLE}</h1></div>
<div class="sn-links"><a href="/covid19/trial-data/">Vaccine trial audit →</a><a href="#coverage">File coverage</a><a href="#method">Method</a><button type="button" data-copy>Copy link</button><button type="button" id="sn-print">Print / PDF</button></div></div>
<div class="sn-counts"><a href="#coverage"><b>{len(SOURCES)}</b> source files</a><a href="#coverage"><b>{total("columns"):,}</b> numeric columns</a><a href="#method"><b>{total("random_formulas")}</b> random formulas found</a><a href="#finding"><b>1</b> sequence to review</a></div>
<section class="sn-hero" id="finding"><div><span class="sn-label">PLOS ONE · 2024 · Origin unresolved</span>
<h2>Published albumin values match a random sequence</h2>
<p>In a study of 300 children with multisystem inflammatory syndrome (MIS-C), two blocks of reported lab values closely follow one sequence from NumPy.</p>
<p class="sn-links">{link(PAPER, "Read study and S1 File")} {link(PUBBUG, "Original finding")}</p></div>
<div class="sn-tally"><p><strong>{MATCHED}</strong> / {N} <span>exact after rounding</span></p>
{block_plot(A)}{block_plot(B)}<small><i></i> Match <i></i> Difference · Squares grouped by result</small></div></section>
<div class="sn-why"><b>What the match means</b><p>The authors describe a medical record review. All 191 predictions preserve the workbook’s low or normal classification. The release could contain substituted numbers that preserve genuine categories. The released file alone cannot establish fabrication or intent.</p></div>
<div class="sn-grid">{seed_chart()}{impact()}</div>
<section class="sn-card sn-article"><h2>Follow the numbers into the paper</h2>
<p><b>Worksheet → Table 3.</b> Column BA classifies AZ values below 3.5 as low. All 300 stored classifications agree with that rule. The first 109 rows contribute 83 low values, then the two blocks add 46 and zero. That reproduces {link("https://doi.org/10.1371/journal.pone.0313843.t003", "129 of 300 (43%)")}.</p>
<p><b>Abstract → Table 5.</b> The {link(PAPER + "#abstract0", "abstract")} says albumin was among the markers without a significant association. The Results and {link("https://doi.org/10.1371/journal.pone.0313843.t005", "Table 5")} report an association with cardiovascular involvement (p &lt; 0.001). This inconsistency stands separately from the sequence finding.</p></section>
{inventory()}{method()}</div>"""


def export(folder):
    def write(file, rows):
        with (folder / file).open("w", newline="", encoding="utf-8") as stream:
            out = csv.DictWriter(stream, fieldnames=rows[0].keys())
            out.writeheader()
            out.writerows(rows)

    write(
        "coverage.csv",
        [
            dict(
                title=s["title"],
                group=s["group"],
                format=s["format"],
                url=s["url"],
                status=file_status(ROWS[s["id"]]),
                **{k: v for k, v in ROWS[s["id"]].items() if k != "signal"},
            )
            for s in SOURCES
        ],
    )
    write(
        "seeds.csv",
        [{"seed": s, "exact": v, "total": N} for s, v in CASE["controls"].items()],
    )
    write(
        "impact.csv",
        [
            {
                "rows": g["id"],
                "n": g["n"],
                "with_low": g["counts"][0],
                "with_normal": g["counts"][1],
                "without_low": g["counts"][2],
                "without_normal": g["counts"][3],
                "odds_ratio": g["odds"],
                "lower": g["ci"][0],
                "upper": g["ci"][1],
                "pearson_p": g["pearson_p"],
            }
            for g in CASE["groups"]
        ],
    )
    (folder / "results.json").write_bytes((ROOT / "results.json").read_bytes())
