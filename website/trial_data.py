"""Static vaccine trial audit. Only aggregate counts and public source locators."""

import csv
import json
from pathlib import Path

from synthetic import GIT, link, strip

ROOT = Path(__file__).resolve().parents[1] / "research/data/trial-integrity"
TITLE = "Vaccine trial data audit"
# Public FDA reading-room collections. The reference is the published file number.
COLLECTIONS = {
    "Pfizer 16+": "0j4qhwdxy6i1zlpxkruv75ve7jxchgxt",
    "Pfizer 12–15": "plc54cjdp7qt2wt8z5ixja46qu9g0pso",
    "Moderna BLA": "3psctdrfhsuz9cmyzufi57z78faps9d9",
    "Moderna EUA": "jpvuin4b3ijdw412qedj5nvo45r26l15",
}
BRANDS = ["Pfizer", "Moderna", "AstraZeneca"]
TRIALS = [
    "C4591001 · 16+ filing · S1",
    "mRNA-1273 P301 · S3",
    "AZD1222 · US and Oxford studies",
]


def read(key):
    return json.loads((ROOT / (key + ".json")).read_text(encoding="utf-8"))


FILES = read("files")
INDEX = {x["id"]: x for x in FILES}
RECORDS = read("inventory")
REGISTRY = read("registry")
SOURCES = read("sources")
AZ = read("az")
MOD = read("moderna")
OUT = read("outcomes")
TESTED = sum(bool(x["report"]["checks"]) for x in FILES)


def ref(key, text):
    return link(SOURCES[key]["url"], text)


def number(key):
    return sum(x["report"].get(key) or 0 for x in FILES)


def bar(name, n, total, tone="mint"):
    return f"<p><span>{name}</span><b>{n:,} / {total:,}</b></p>" + strip(n, total, tone)


def tabs():
    html = ""
    for i, brand in enumerate(BRANDS):
        data = [x for x in FILES if x["brand"] == brand]
        yes = sum(bool(x["report"]["checks"]) for x in data)
        html += f'''<a href="?product={brand}#findings" data-product="{brand}" aria-current="{"true" if not i else "false"}">
        <b>{brand}</b><span>{yes} of {len(data)} files tested</span>{strip(yes, len(data))}</a>'''
    return (
        '<div role="group" class="td-tabs" aria-label="View findings by product">'
        + html
        + "</div>"
    )


def lab(brand):
    labels = {
        "Pfizer": [("pfizer-lb", "Lab results"), ("pfizer-is", "Immunogenicity")],
        "Moderna": [
            ("moderna-p301-s3-lb", "Lab results"),
            ("moderna-p301-s3-is", "Immunogenicity"),
            ("moderna-p301-s3-vs", "Vital signs"),
        ],
        "AstraZeneca": [
            ("az-blood", "Blood panel"),
            ("az-cov-status", "Case substudy"),
        ],
    }
    text = {
        "Pfizer": "Only 30,380 of 80,321 laboratory rows have numeric standardized results. The screen separates tests, units and specimens. Original instrument exports were unavailable.",
        "Moderna": "The lab table contains 44,152 rows but no numeric standardized results. Immune response and vital signs allowed separate tests. They cannot fill that gap.",
        "AstraZeneca": "The Oxford blood panel includes albumin, creatinine and platelets across repeated visits. The separate case workbook includes age and timing. Neither gives a complete clinical cohort.",
    }
    metrics = "".join(
        f"<div><strong>{INDEX[k]['report']['values']:,}</strong><span>{label}</span></div>"
        for k, label in labels[brand]
    )
    source = (
        ref("az-blood", "Oxford source data")
        if brand == "AstraZeneca"
        else ref("fda", "FDA files")
    )
    return f"""<article class="sn-card"><span class="sn-label">01 / Measurements</span><h2>Which numbers were available?</h2>
    <div class="td-figures">{metrics}</div><p>Counts show numeric entries in selected files. One person can contribute many values.</p><p>{text[brand]}</p>
    <p class="sn-links">{source}<a href="#files" data-area="Labs">Inspect files ↓</a></p></article>"""


def safety(brand):
    data = OUT[brand.lower()]
    n, m, delta = (data[key] for key in ["reported", "matched", "source_only"])
    s = data["serious_events"]
    a = (
        "All 2,192 were solicited reactions. The reviewer guide specifies a separate analysis for this entire category. Seriousness was blank in these rows."
        if brand == "Pfizer"
        else "1,428 were coded as reactions and 31 as other adverse events. Seriousness was blank for 23 and marked no for 1,436."
    )
    version = (
        """<p><b>Release check</b> · Of 39,527 events in the supplement, 39,495 matched the main file by participant and clinical fields. Only the supplement had 32 reactions and only the main file had six. The totals marked serious or fatal were unchanged.</p>"""
        if brand == "Pfizer"
        else """<p><b>Release check</b> · Event numbers suggested 44 death flag changes. Matching by participant and clinical fields resolved them. Partial dates explained all 65 date differences. All 39,215 events matched S27 at the same date precision.</p>"""
    )
    return f"""<article class="sn-card"><span class="sn-label">02 / Adverse events</span><h2>{delta:,} rows outside the analysis table</h2>
    <div class="sn-pair">{bar("Events linked", m, n)}{bar("Marked serious and linked", s, s, "blue")}</div>
    <p>The bars compare source rows with rows in the adverse-event analysis file. All {s:,} events marked serious linked. None of the {delta:,} unlinked rows was marked fatal.</p>
    <p>{a} A blank is unknown.</p>{version}
    <p class="sn-links"><a href="#files" data-area="Adverse events">Inspect files ↓</a> {ref("pf-guide", "Guide §5.2.3") if brand == "Pfizer" else '<a href="#reactions">Trace 1,428 reactions ↓</a>'} <a href="outcomes.json">Linkage results ↗</a></p></article>"""


def deaths(brand):
    d = OUT[brand.lower()]
    text = (
        "All eight comparison sources identified the same 38 people. In 23 of 48 death-detail rows the information was collected later than the date of death."
        if brand == "Pfizer"
        else "Death details, demographics and adverse-event records identified the same 44 people. The disposition file listed death as the reason for leaving for 42. The other two deaths are recorded elsewhere."
    )
    return f"""<article class="sn-card"><span class="sn-label">04 / Deaths</span><h2>How many people died?</h2>
    <div class="td-figures"><div><strong>{d["fatal_outcomes"]}</strong><span>Fatal event rows</span></div><div><strong>{d["deaths"]}</strong><span>Distinct people</span></div>
    <div><strong>{d["date_mismatch"]}</strong><span>Date conflicts</span></div></div>
    <p>One person can have multiple fatal events. Subject and demographic records agreed on the death dates. {text}</p>
    <p>These are file totals across arms and follow-up periods. They cannot establish cause of death or compare risks.</p>
    <p class="sn-links"><a href="#files" data-area="Deaths">Inspect files ↓</a> <a href="/covid19/mortality/">Day-zero mortality →</a></p></article>"""


def efficacy(brand):
    if brand == "Pfizer":
        e = OUT["pfizer"]["efficacy"]

        def pair(k):
            return " vs ".join(map(str, e[k]))

        return f"""<article class="sn-card"><span class="sn-label">03 / Efficacy</span><h2>Three placebo cases explain the gap</h2>
        <div class="td-figures"><div><strong>{pair("eligible")}</strong><span>First pass</span></div><div><strong>{pair("restricted")}</strong><span>After cohort rules</span></div></div>
        <p>Each pair shows vaccine versus placebo COVID-19 cases from seven days after dose two. We selected first qualifying cases and then required no major protocol deviation and excluded the separate HIV cohort.</p>
        <p>The second count agrees with the April 2021 announcement. We checked these rules after seeing the totals. A matching count cannot verify the exact case list.</p>
        <p class="sn-links">{ref("pf-release", "Announcement")} {ref("pf-review", "FDA pp. 30–33")} {ref("pf-plan", "Plan")}</p></article>"""
    rows = ""
    for release, endpoints in MOD["release_counts"].items():
        pairs = [
            " vs ".join(str(x) for x in endpoints[c]["adttea"])
            for c in ("COVIDA", "COVIDSVA")
        ]
        rows += f'<tr><th scope="row">{release}</th><td>{pairs[0]}</td><td>{pairs[1]}</td></tr>'
    return f"""<article class="sn-card"><span class="sn-label">03 / Efficacy</span><h2>Three releases of the same trial</h2>
    <table><thead><tr><th>File</th><th>COVID-19</th><th>Severe</th></tr></thead><tbody>{rows}</tbody></table>
    <p>Each pair shows vaccine versus placebo cases from 14 days after dose two. The releases overlap. Do not add them.</p>
    <p>In S3, a simple rule using any earlier asymptomatic infection reproduced the totals but swapped one severe placebo case. Applying the scheduled-test rules matched all 799 symptomatic and 108 severe cases by participant and date.</p>
    <p class="sn-links">{ref("m-0", "Interim")} {ref("m-1", "Final review")} {ref("m-def", "Rules pp. 19–20")} <a href="censoring.json">Recheck ↗</a></p></article>"""


def astra():
    pairs = sum(
        s.get("sae_terms", 0) * len(s.get("arms", []))
        for s in AZ["studies"]
        if s["results"]
    )
    if pairs != 1780 or any(
        a["term_issues"] or not a["bounds_ok"]
        for s in AZ["studies"]
        for a in s.get("arms", [])
    ):
        raise ValueError("Revisit registry counts")
    return f"""<article class="sn-card"><span class="sn-label">02 / Adverse events</span><h2>Trial summaries only</h2>
    <div class="sn-pair">{bar("Selected trials with posted results", 4, 10)}{bar("Term and arm counts within bounds", pairs, pairs, "blue")}</div>
    <p>These checks compare affected people with each arm’s size and event count. Individual safety records were unavailable.</p>
    <p>The US registry labels adverse events as double-blind, yet the serious event totals of 1,039 and 467 people match the overall two-year table. The reporting window needs clarification.</p>
    <p class="sn-links">{ref("NCT04516746", "US trial results")} {ref("az-paper", "Table 1")} <a href="az.json">All ten trials ↗</a></p></article>
    <article class="sn-card"><span class="sn-label">03 / Efficacy · Reporting error</span><h2>The text uses non-cases as totals</h2>
    <table><thead><tr><th>After dose 1</th><th>Vaccine</th><th>Placebo</th></tr></thead><tbody>
    <tr><th>Prose</th><td>287 / 20,302</td><td>303 / 9,997</td></tr>
    <tr><th>Table S6</th><td>287 / 20,589</td><td>303 / 10,300</td></tr>
    <tr><th>Registry</th><td>287 / 20,589</td><td>303 / 10,300</td></tr></tbody></table>
    <p>Subtracting the cases from each table total gives the exact denominator in the text. The printed placebo rate of 2.9% agrees with the table. The text gives 3.0%.</p>
    <p>The reported 54.5% efficacy uses person-time rates. This error alone does not show that anyone was removed.</p>
    <p class="sn-links">{ref("az-supplement", "Appendix pp. 21 and 37")} {ref("NCT04516746", "Outcome 18")}</p></article>
    <article class="sn-card"><span class="sn-label">04 / Deaths</span><h2>Two different ways of counting</h2>
    <table><thead><tr><th>US trial</th><th>Vaccine</th><th>Placebo</th></tr></thead><tbody>
    <tr><th>Death exits</th><td>62</td><td>32</td></tr><tr><th>Safety totals</th><td>62 / 21,587</td><td>33 / 10,793</td></tr></tbody></table>
    <p>The flow chart counts deaths given as reasons for withdrawal. The safety table counts deaths by treatment received. One fatal adverse-event withdrawal in placebo could explain the difference.</p>
    <p>Follow-up includes unblinding and outside vaccination. Verifying the link requires individual records.</p>
    <p class="sn-links">{ref("az-followup", "Follow-up p. 5")} {ref("az-request", "Access policy")}</p></article>"""


def findings(i, brand):
    content = astra() if i == 2 else safety(brand) + efficacy(brand) + deaths(brand)
    parts = [d for d in FILES if d["brand"] == brand]
    sub = (
        "Selected study files and figure data. Eight files report group summaries only. Full participant safety and efficacy files require approval."
        if i == 2
        else "Safety checks cover all dates in these releases. Only efficacy counts use the trial’s post-dose window."
    )
    return f'''<section data-findings="{brand}"><div class="td-title"><h2>{brand}</h2><span>{TRIALS[i]}</span></div>
    <p>{sub} <a href="../trial-day-zero/?product={brand}">Recalculate from day 0 →</a></p><div class="sn-grid">{lab(brand)}{content}</div>
    <p class="sn-links">{sum(d["report"]["values"] for d in parts):,} numeric entries across releases · {sum(d["report"]["windows"] for d in parts):,} windows <a href="#files" data-area="">All {brand} files ↓</a></p>{reaction_panel() if brand == "Moderna" else ""}</section>'''


def index_rows():
    az = [
        dict(
            **{
                k: d[k]
                for k in (
                    "brand",
                    "release",
                    "trial",
                    "domain",
                    "format",
                    "bytes",
                    "member",
                    "id",
                )
            },
            reason="",
            reference=d["paper"],
            state="Reviewed",
        )
        for d in FILES
        if d["brand"] == "AstraZeneca"
    ]
    rows = []
    for src in RECORDS + az:
        row = src.copy()
        if row["brand"] == "AstraZeneca":
            row["source"] = row["reference"]
            row["locator"] = row["id"]
        else:
            collection = next(
                value
                for key, value in COLLECTIONS.items()
                if row["release"].startswith(key)
            )
            if not row["reference"].isdigit():
                raise ValueError("Invalid source reference")
            row["source"] = (
                "https://fdahhs.ent.box.com/s/"
                + collection
                + "/file/"
                + row["reference"]
            )
            row["locator"] = row["reference"]
        match = INDEX.get(row["id"])
        if row["state"] == "Unreviewed":
            row["area"] = "Supporting"
            for area, domains in {
                "Adverse events": "AE FAAE FAOT HO FAHO CE FACE ADAR ADAR1 ADAR2 ADFACEVD",
                "Deaths": "DM DS DD ADSLSF",
                "Labs": "LB IS VS EG MB MO",
                "Exposure": "EX EC ADEX",
                "Efficacy": "FAEF",
            }.items():
                if row["domain"].removeprefix("SUPP") in domains.split():
                    row["area"] = area
        else:
            row.update(area=match["area"], sha256=match["sha256"])
            if row["state"] == "Duplicate":
                row["reason"] = "Same file as " + match["id"] + ". Counted once."
            else:
                r = match["report"]
                row.update(
                    release=match["release"],
                    title=match["title"],
                    state="No match" if r["checks"] else "No sequence",
                    fields=r.get("selection")
                    or ", ".join(f"{k} ({v:,})" for k, v in r["fields"].items()),
                    groups=", ".join(r["groups"]),
                    reason=match.get("description", ""),
                    **{
                        k: r.get(k)
                        for k in (
                            "rows",
                            "values",
                            "prefixes",
                            "windows",
                            "checks",
                            "qualified_removed",
                            "formulas",
                            "random_formulas",
                            "flags",
                        )
                    },
                )
                if not r["checks"]:
                    row["reason"] += (
                        " No selected numeric field with usable values."
                        if not r["values"]
                        else " Too few values or too little variation for a sequence test."
                    )
        rows.append(row)
    return sorted(
        rows,
        key=lambda r: (
            ["No match", "No sequence", "Duplicate", "Unreviewed"].index(r["state"]),
            BRANDS.index(r["brand"]),
            r["trial"],
            r["domain"],
        ),
    )


def inventory():
    def options(values):
        return "".join(f"<option>{item}</option>" for item in values)

    duplicate = sum(r["state"] == "Duplicate" for r in RECORDS)
    pending = sum(r["state"] == "Unreviewed" for r in RECORDS)
    return f"""<section class="sn-card sn-files" id="files"><span class="sn-label">File inventory</span>
    <h2>Which records were tested?</h2>
    <p>{len(RECORDS)} FDA listings and 22 AstraZeneca study files. {TESTED} had testable sequences, {len(FILES) - TESTED} had none, {duplicate} were duplicate listings and {pending} remain unreviewed. Expand any file for the reason or calculation.</p>
    <div class="sn-fields">
    <label class="sn-field">Search files<input id="td-find" type="search" placeholder="Trial, release or field"></label>
    <label class="sn-field">Product<select id="td-brand"><option value="">All products</option>{options(BRANDS)}</select></label>
    <label class="sn-field">Data<select id="td-area"><option value="">All data</option>{options(["Labs", "Adverse events", "Deaths", "Efficacy", "Exposure", "Supporting"])}</select></label>
    <label class="sn-field">Screen<select id="td-state"><option value="">Every status</option>{options(["Reviewed", "No match", "No sequence", "Unreviewed", "Duplicate"])}</select></label>
    <button id="td-reset" type="button">Reset</button></div>
    <div class="sn-links"><b id="td-total" aria-live="polite">File list available as CSV</b><a href="coverage.csv" download>All listings ↓</a><a href="files.json" download>Screen results ↓</a></div>
    <div id="td-rows"></div><div class="td-page"><button id="td-prev" hidden>← Previous</button><button id="td-next" hidden>Next files →</button></div></section>"""


def page():
    if (
        number("flags")
        or number("random_formulas")
        or number("formula_text")
        or len(INDEX) != len(FILES)
        or len({d["sha256"] for d in FILES}) != len(FILES)
    ):
        raise ValueError("Recheck findings before publication")
    if any(
        any(r["discordant_member_date_pairs"]) or any(r["discordant_memberships"])
        for r in read("censoring")["endpoints"].values()
    ):
        raise ValueError("Review updated endpoint findings")
    pending = sum(r["state"] == "Unreviewed" for r in RECORDS)
    return f"""<div class="wrap sn td">
    <div class="sn-top"><div><p class="sn-label">Data integrity · 29 Dec 2026</p><h1>{TITLE}</h1></div>
    <div class="sn-links"><a href="../trial-day-zero/">Day 0 &amp; exclusions →</a><a href="#compare">Compare coverage</a><a href="#files">File inventory</a><a href="#limits">Gaps &amp; method</a><button type="button" data-copy>Copy link</button><button type="button" id="td-print">Print / PDF</button></div></div>
    <section class="sn-hero"><div><span class="sn-label">Numerical screen · Three vaccines</span>
    <h2>No matches to the random sequences tested</h2>
    <p>We compared ordered values with fixed outputs from common random number generators. A negative screen cannot authenticate a record or rule out fabrication.</p>
    <div class="sn-links"><a href="#files" id="td-pending">{pending} FDA listings outside this screen ↓</a></div></div>
    <div class="sn-tally"><p><strong>{TESTED}</strong> / {len(FILES)} <span>files with testable sequences</span></p>
    <div class="td-dots" aria-hidden="true">{"".join("<i></i>" if i < TESTED else "<i class='off'></i>" for i in range(len(FILES)))}</div>
    <small>Each dot represents one distinct file. The {len(FILES) - TESTED} grey dots lacked usable sequences. Trials and participants overlap.</small></div></section>
    <div class="sn-why"><b>Reporting error</b><span>The AstraZeneca appendix uses non-case counts as totals for both groups. The cases and denominators agree in the table and registry. <a href="?product=AstraZeneca#findings" data-jump="AstraZeneca">See the arithmetic ↓</a></span></div>
    {summary()}
    <div id="findings"><span class="sn-label td-instruction">Explore by vaccine</span>{tabs()}<p class="td-hint">Bars show the share of reviewed files with testable sequences. Select a vaccine for the clinical checks.</p>
    {"".join(findings(i, b) for i, b in enumerate(BRANDS))}</div>
    {inventory()}
    <section class="sn-card" id="limits"><span class="sn-label">Scope &amp; missing evidence</span><h2>How much could we verify?</h2>
    <p>We indexed 516 Pfizer and 364 Moderna file listings across FDA submissions. {pending} remain unreviewed for numerical sequences. The <a href="../trial-day-zero/">day 0 analysis</a> separately examines protocol deviation files and follow-up dates. Two Moderna clinical event files (S5 and S80 FACE) were listed but could not be retrieved. We did not audit every case form, diary or protocol deviation.</p>
    <p>The AstraZeneca sources include selected figure measurements, derived results and group summaries. We found no unrestricted full trial files linking safety, efficacy and deaths. The registry also gives conflicting time windows for severe illness in outcome 10.</p>
    <p>After removing four unrelated matches, the intervention search retained {len(REGISTRY)} registrations. {sum(d["results"] for d in REGISTRY)} have posted results and {sum(d["plan"] == "YES" for d in REGISTRY)} list plans to share individual data. These are search leads, including other sponsors, product combinations and comparators. A sharing plan does not guarantee access.</p>
    <p class="sn-links"><a href="registry.csv" download>Trial search ↓</a> {ref("fda", "FDA index")} {ref("az-share", "Oxford policy")} {ref("az-request", "AstraZeneca policy")}</p>
    <h2>What did the sequence check measure?</h2>
    <p>We extracted {number("values"):,} numeric entries, including repeated measurements and timing fields. We tested {number("prefixes"):,} column starts and {number("windows"):,} overlapping 32-row windows against 10,080 settings from eight reference families. No direct random formulas appeared in the reviewed workbooks.</p>
    <p>Each test allows a shift and positive scale. The correlation threshold is 0.9999 for 8–11 numbers and 0.999 for longer sequences. Other seeds, rounding, reordering and omitted rows can hide patterns. A match can also reflect legitimate simulation or imputation.</p>
    <p class="sn-links">{link(GIT + "docs/TRIAL_NUMBERS.md", "Method & code")} <a href="/covid19/synthetic/">Separate albumin investigation →</a> <a href="/covid19/papers/?report=trial-data#library">Browse sources →</a></p></section></div>"""


def write_csv(dest, rows):
    def safe(v):
        if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + v
        return v

    with dest.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(dict.fromkeys(k for row in rows for k in row))
        )
        writer.writeheader()
        for row in rows:
            writer.writerow({k: safe(v) for k, v in row.items()})


def export(dest):
    rows = index_rows()
    if len({r["locator"] for r in rows}) != len(rows):
        raise ValueError("Ambiguous public file reference")
    (dest / "coverage.json").write_text(
        json.dumps(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    write_csv(dest / "coverage.csv", rows)
    write_csv(
        dest / "registry.csv",
        [
            dict(
                d,
                brands=" / ".join(d["brands"]),
                url="https://clinicaltrials.gov/study/" + d["id"],
            )
            for d in REGISTRY
        ],
    )
    for key in [
        "files",
        "outcomes",
        "moderna",
        "censoring",
        "az",
        "reactions",
        "partitions",
    ]:
        filename = key + ".json"
        (dest / filename).write_bytes((ROOT / filename).read_bytes())


def summary():
    areas = ["Labs", "Adverse events", "Efficacy", "Deaths", "Exposure"]
    rows = ""
    for area in areas:
        cells = ""
        for brand in BRANDS:
            subset = [f for f in FILES if f["brand"] == brand and f["area"] == area]
            tested = sum(bool(f["report"]["checks"]) for f in subset)
            cells += (
                f'<td><a href="#files" data-maker="{brand}" data-area="{area}">{tested} / {len(subset)}{strip(tested, len(subset))}</a></td>'
                if subset
                else "<td>—</td>"
            )
        rows += f'<tr><th scope="row">{area}</th>{cells}</tr>'
    return f"""<section class="td-summary sn-card" id="compare"><h2>Numerical coverage by data type</h2>
    <p>Each cell shows files with an eligible sequence out of all reviewed files. Select a count to see the file list. A dash means no file was available for that screen.</p>
    <table><thead><tr><th>File group</th><th>Pfizer</th><th>Moderna</th><th>AstraZeneca</th></tr></thead><tbody>{rows}</tbody></table>
    <p>Clinical event and hospitalization records are grouped with adverse events. The deaths group includes disposition, timing and collection records. The one AstraZeneca efficacy workbook contains selected case and timing data only.</p>
    <p><b>What to check next</b> · Verify the remaining unmatched reactions against original diaries and case forms. Reconcile AstraZeneca’s reporting windows against individual records if access is granted.</p>
    <p class="sn-links td-pdf"><a href="https://djsho.eu/covid19/trial-data/">Open the searchable file inventory and source links ↗</a></p></section>"""


def reaction_panel():
    data = read("reactions")
    primary = data["primary"]
    expanded = data["expanded_mapping"]
    n = data["reaction_rows"]
    if (
        data["removal_flag_key_disagreements"]
        or data["unlinked"] != OUT["moderna"]["source_only"]
    ):
        raise ValueError("Check removal flags against the separate reaction tables")
    return f"""<article class="sn-card" id="reactions">
    <span class="sn-label">Moderna · P301 S3 · Separate reaction records</span>
    <h2>Where did the 1,428 reactions go?</h2>
    <p>The reviewer guide documents all 1,459 unlinked rows. The supplement flags exactly {n:,} reactions from {data["people"]:,} participants for removal from the main adverse-event analysis. We checked the two separate reaction tables.</p>
    <div class="td-figures"><div><strong>{data["medically_attended"]}</strong><span>Received medical attention</span></div>
    <div><strong>{data["grade_3"]}</strong><span>Grade 3 reactions</span></div><div><strong>{data["grade_4"]}</strong><span>Grade 4 reactions</span></div>
    <div><strong>{data["marked_serious"]}</strong><span>Marked serious</span></div></div>
    <p>These counts overlap. Both grade 4 reactions involved the same participant. Both were medically attended and both appear with the same worst grade in the seven-day analysis. Intensity and regulatory seriousness are separate classifications. All 1,428 were recorded as resolved.</p>
    <div class="sn-pair">{bar("Same participant, symptom, dates and grade", primary["same_grade"], n)}
    {bar("Without reusing a matching symptom-day", primary["same_grade_without_day_reuse"], n, "blue")}
    {bar("With four additional symptom mappings", expanded["same_grade"], n)}</div>
    <p>The bars show possible matches, allowing a reaction day anywhere within the reported episode. The first mapping leaves {primary["no_same_grade_candidate"]} unresolved. Grouping migraine with headache and adding three vaccination-site synonyms reduces that to {expanded["no_same_grade_candidate"]}. The test cannot establish which episodes were counted in published tables.</p>
    <p><b>What about the other 31?</b> In 23 rows the terms, dates and seriousness are blank. Eight lack a recorded exposure date and actual treatment arm and have no corresponding subject analysis record. These data cannot establish that those eight events followed a dose.</p>
    <p><b>Repeated rows</b> · Splitting the full reaction files for S80, S5 and S3 by local and systemic symptoms reproduced all six separate files byte for byte. The split follows the guide (§4.1). It repeats {read("partitions")["repeated_numeric_observations"]:,} numeric entries without adding independent observations.</p>
    <p class="sn-links">{ref("m-guide", "Reviewer guide")} {ref("m-3", "Plan pp. 63–64")} {ref("m-1", "FDA review")} <a href="reactions.json">Counts ↗</a> <a href="partitions.json">Split checks ↗</a></p></article>"""
