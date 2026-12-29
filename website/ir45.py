"""Static, aggregate-only reconstruction of FDA request 45."""

import csv
from html import escape as h

from assessments import heading
from events import switch
from synthetic import GIT, link
from trial_day_zero import ROOT, grid, read

TITLE = "FDA request 45 · The 29 missing rows"
FILES = {
    "moderna_ir45": "Moderna",
    "ir45_correspondence": "Correspondence",
    "pfizer_ir45": "Pfizer",
    "az_ir45": "AstraZeneca",
}
SCOPES = {"dose2": "Absent · Dose 2", "dose1": "In reply · Dose 1", "any": "Both doses"}
RULES = {
    "any": "28 days after either dose",
    "study": "First 28 study days",
    "initial": "28 days after dose 1 only",
    "before": "Before dose 2, no day limit",
    "late": "Earliest possible calendar cutoff",
    "protocol": "Per-protocol participants",
    "week": "First 7 days after either dose",
    "day28": "Include day 28 as well",
    "no_zero": "Days 1–28, skip day 0",
    "serious": "Serious events only",
    "attended": "Medically attended only",
    "first_person": "One event per person",
}
TERMS = ["Chest pain", "Chest discomfort", "Myocardial infarction"]
ARMS = ["Vaccine", "Placebo"]


def source(report, i, label):
    return link(report["sources"][i]["url"], label)


def lines(title, series, note):
    limit = max(1, max(max(v) for v in series.values()))
    body = ""
    for label, values in series.items():
        marks = "".join(
            f'<div><svg aria-hidden="true" viewBox="0 0 100 8" preserveAspectRatio="none"><rect width="{100 * v / limit:.2f}" height="8" /></svg><b>{v}</b></div>'
            for v in values
        )
        body += f"<li><span>{h(label)}</span>{marks}</li>"
    return f"""<article class="dz-panel ir-bars"><h3>{title}</h3>
    <p>{note}</p><div class="ir-legend"><span>Vaccine</span><span>Placebo</span></div>
    <ul>{body}</ul></article>"""


def exposure(k, z):
    clinical = {
        label: z[v]
        for label, v in [
            ("Medically attended", "medically_attended"),
            ("Serious", "serious"),
            ("Hospitalized", "hospitalized"),
            ("Life-threatening", "life_threatening"),
            ("Related", "related"),
            ("Fatal", "fatal"),
        ]
    }
    ages = {**z["age"], "Male": z["sex"]["M"], "Female": z["sex"]["F"]}
    return f"""<div data-scope="{k}">
    <div class="ir-caption"><b>{SCOPES[k]}</b><span>{sum(z["rows"])} events in {sum(z["people"])} participants</span></div>
    <div class="ir-panels">
    {lines("Reported events", {t: z["term"][t]["rows"] for t in TERMS}, "Rows per term. One person can have several.")}
    {lines("Days since injection", z["onset"], "Day 0 includes the entire injection date.")}
    {lines("Clinical flags", clinical, "Flags can overlap. Investigators assessed relatedness.")}
    {lines("Who reported events?", ages, "People by age and sex, counted once per breakdown.")}
    </div>
    </div>"""


def gap(m):
    bars = "".join(
        f'<i aria-hidden="true" class="ir-{k}"></i>' for k in ["in"] * 19 + ["out"] * 29
    )
    panels = "".join(exposure(k, m[k]) for k in SCOPES)
    return f"""<div class="ir-summary"><div><span>In the reply</span><strong>19</strong><p>All after dose 1</p></div>
    <div class="ir-glyphs" aria-hidden="true">{bars}</div>
    <div><span>Absent from reply</span><strong>29</strong><p>All after dose 2</p></div></div>
    <section id="rows">
    {heading("01 · Moderna P301", "What was left out?", "Each square above is one of 48 qualifying event records. The 29 absent rows involve 13 vaccine and 13 placebo recipients.")}
    {switch("scope", "Which event records", SCOPES.items())}{panels}
    <div class="ir-print">{grid(["Counts", "D2<br>Vax", "D2<br>Plac.", "D1<br>Vax", "D1<br>Plac.", "Both<br>Vax", "Both<br>Plac."], summary(m), "Event rows by dose and arm. Age and sex count people.")}</div>
    <div class="dz-callout"><b>Two serious heart attacks</b> after Moderna dose 2 were both assessed as unrelated. Investigators marked one chest pain and three chest discomfort events as related in three vaccine recipients. These occurred on days 0, 3, 7 and 20. All four resolved. There were no fatal events among the 29.</div>
    <p class="dz-fine">D2 marks dose 2 and D1 marks dose 1. Counts are unadjusted for arm size. Time intervals vary in length. Three of the four day-zero reports have recorded times after injection. One has a date only.</p>
    </section>"""


def rules(m):
    def entry(k):
        x = m["filters"][k]
        return [
            RULES[k],
            x["dose1"],
            x["dose2"],
            '<b class="ir-yes">Exact</b>' if x["matches_reply"] else "No",
        ]

    options = switch(
        "rule", "Selection rules", [("key", "Main checks"), ("more", "Other filters")]
    )
    tables = "".join(
        f'<div data-rule="{k}">'
        + grid(["Rule", "Dose 1", "Dose 2", "Match"], [entry(s) for s in keys], name)
        + "</div>"
        for k, keys, name in [
            ("key", list(RULES)[:6], "Which rules reproduce every row?"),
            ("more", list(RULES)[6:], "Alternative windows and eligibility rules"),
        ]
    )
    return f"""<section class="ma-page" id="why">
    {heading("02 · Reconstruct the filter", "Why exactly these 29?", "Two rules reproduce the same 19 rows. Both stop before the second-dose reports begin. The submitted table contains no query or explanation that distinguishes the rules.")}
    <article class="dz-panel ir-clock">
    <h3>One clock starts over at each injection</h3>
    <p>Every first-dose row in the reply began on study days 2–26. All 29 absent events began on study days 29–56. The first injection is study day 1.</p>
    <div class="ir-clockline"><div>Study days 1–28<b>19 included</b></div><div>Study days 29–56<b>29 absent</b></div></div>
    <p>Using the study day field <code>ASTDY</code> instead of the day since the latest injection <code>MRDSTDY</code> would reproduce the gap. A dose-one restriction would also work. Both explanations remain hypotheses.</p></article>
    <div class="dz-columns"><article class="dz-panel ir-rules">{options}{tables}
    <p>“Exact” requires the same individual records. Each filter uses the three requested terms.</p></article>
    <article class="dz-panel"><h3>What else can we rule out?</h3>
    <p><b>A single cutoff by onset date fails.</b> By the last onset represented in the reply, 23 of the absent dose-two events had already started. This does not tell us when they were entered.</p>
    <p><b>Repeat reports cannot explain it.</b> None of the 26 people in the absent rows was among the 18 in the reply.</p>
    <p><b>Rounding makes no difference.</b> The sponsor’s time-based calculation shifts one event by one day relative to calendar counting. All 48 remain eligible under either approach.</p>
    <p><b>Both arms were affected.</b> The gap includes all 14 vaccine and all 15 placebo records after dose 2, across all grades.</p></article></div>
    <div class="dz-columns"><article class="dz-panel"><h3>Three blank grades</h3>
    {grid(["Grade", "D1<br>Vax", "D1<br>Plac.", "D2<br>Vax", "D2<br>Plac."], [[k, *m["dose1"]["grade"][k], *v] for k, v in m["dose2"]["grade"].items()], "Numeric grades in the trial files")}
    <p>In the reply, the three blank grades belong to two heart attacks and one chest pain event. All three are serious Grade 4 events in the trial files. The other 16 grade cells match the text labels. The {source(m, 4, "trial data dictionary")} provides text severity labels only for Grades 1–3. A separate grade field contains the missing values.</p></article>
    <article class="dz-panel"><h3>The rows are out of sequence</h3>
    <p>The FDA asked for ascending onset day within each dose and group. The day goes backwards four times in the vaccine arm and three times on placebo.</p>
    <p>Sorting by participant code within each arm reproduces the order of all 19 rows. A copied listing or the wrong field could explain these features. Neither the software used nor anyone’s intent can be determined from the ordering.</p>
    <p>Severity and seriousness are separate. The three blank-grade rows retain their serious status. In the absent rows, one Grade 4 chest pain event was recorded as nonserious.</p></article></div>
    </section>"""


def history(m, c):
    early = m["clinical_review"]["sponsor_people"]
    cols = [[t, *m["dose1"]["term"][t]["people"], *early[t]] for t in TERMS]
    cov = c["coverage"]
    return f"""<section class="ma-page" id="fda">
    {heading("03 · Correspondence", "Did the FDA notice?", "The FDA reviewed evidence beyond the 19 rows. We found no explicit acknowledgement of the missing dose-two block, demand for a corrected table or replacement reply in the released records we checked.")}
    <div class="dz-panel ir-history">
    <article><time>5 Aug 2021</time><div><h3>The full counts were already available</h3><p>Moderna’s {source(m, 2, "Part A study report")}, Table 14.3.1.8.1.1 on PDF pages 2994 and 3015, matches all six arm-by-term participant counts reconstructed from both doses. All 48 events also match the {source(m, 5, "S3")} and {source(m, 9, "S27")} adverse event files.</p></div></article>
    <article><time>13 Jan 2022</time><div><h3>The FDA requests both injections</h3><p>{source(c, 1, "Information request 45")} asks for a table covering 28 days after any injection in the blinded phase. The requested deadline was 10 a.m. Eastern on January 14.</p></div></article>
    <article><time>14 Jan 2022</time><div><h3>Moderna submits amendment 0046</h3><p>The {source(c, 2, "signed cover")} is dated January 14. The {source(c, 3, "response table")} is headed with the request date. All 19 rows say dose 1. We cannot verify the time of receipt.</p></div></article>
    <article><time>28 Jan 2022</time><div><h3>The clinical review goes beyond the reply</h3><p>The {link(m["sources"][3]["url"] + "#page=76", "FDA review, p. 76")} reports chest pain in 10 vs 5 people and heart attack in 5 vs 2 across both MI codes. It does not give a separate chest discomfort count there.</p></div></article>
    </div>
    <div class="dz-columns"><article class="dz-panel ir-report"><h3>Same terms, different coverage</h3>
    {grid(["People", "Reply<br>Vax", "Reply<br>Plac.", "Study<br>Vax", "Study<br>Plac."], cols)}
    <p>These are unique people per term, vaccine then placebo. The study counts include both doses. The broader heart attack count includes a separate term, <b>acute</b> myocardial infarction (2 vaccine, 1 placebo). This explains why the <a href="../mi-followup/">four after dose 2</a> in our earlier analysis become two under the exact wording of this request.</p></article>
    <article class="dz-panel"><h3>One dose-two case is traceable</h3>
    <p>Only one related chest pain report fits the FDA’s first-week description. The event file records Grade 4 pain three elapsed days after dose 2. Moderna counts the injection as day 1 and describes symptoms on day 4 and an emergency visit on day 5.</p>
    <p>{link(m["sources"][3]["url"] + "#page=84", "FDA p. 84")} describes the visit without an ECG or troponin test and later pericarditis with pericardial effusion. The reviewer considered the later serious event possibly related. This shows awareness of a case, without proving that the reviewer spotted a gap in the reply.</p></article></div>
    <article class="dz-panel ir-search"><h3>What else was checked?</h3>
    <p>We searched {cov["members"]:,} filenames in {cov["archives"]} archives. The correspondence check covers {cov["fda_records"]} indexed FDA records dated January 13 through March 25, 2022, all {cov["sponsor_reviewed"]} indexed sponsor files in available sequences 46–57 and two final FDA documents. This totals {cov["pdf_pages"]:,} PDF pages and {cov["docx"]} Word files. We checked the clinical review separately.</p>
    <p>We found one named reply to request 45. Later requests concerned {source(c, 4, "lot release")}, {source(c, 6, "fatigue and joint pain")}, {source(c, 8, "injection site reactions")} and {source(c, 10, "labeling")}. The {source(c, 22, "periodic safety report")} yielded no replacement table. No public sequences 54 or 56 appeared in this index. Unreleased or redacted exchanges and incomplete text extraction remain possible.</p>
    <div class="dz-links"><a href="ir45_correspondence.json" download>Search coverage & sources ↓</a></div></article></section>"""


def others(p, a):
    rows = [[r["term"], *r["dose1"], *r["dose2"]] for r in p["rows"]] + [
        ["Total", *p["dose1"], *p["dose2"]]
    ]
    azrows = [[r["term"], *r["events"]] for r in a["terms"]] + [
        ["Total", *a["exact_events"]]
    ]
    return f"""<section class="ma-page" id="compare">
    {heading("04 · Cross-trial check", "Did Pfizer or AstraZeneca omit dose 2?", "We found no equivalent three-term request and reply for either sponsor. We checked the nearest available evidence. The two tables have different scopes and cannot be used to compare vaccine risks.")}
    <div class="dz-columns"><article class="dz-panel ir-report"><span class="dz-kicker">Pfizer · C4591001</span><h3>14 of 14 second-dose rows found</h3>
    {grid(["Event", "D1<br>Vax", "D1<br>Plac.", "D2<br>Vax", "D2<br>Plac."], rows, "Days 0–27 from the latest dose")}
    <p>All {p["listing"]["matched"]} events in {sum(p["people"])} people match the {source(p, 1, "Pfizer adverse event listing")} and analysis file. The matched fields include dose number, onset date and relative day. D1 and D2 identify the last dose.</p>
    <p>A cutoff at study day 28 would retain 25 rows, including five after dose 2. The second injection often fell inside that first window. Nine would be lost.</p>
    <p>We searched {p["correspondence"]["pdfs"]} correspondence PDFs. A {source(p, 5, "separate FDA response")} includes both doses. Pfizer’s {source(p, 2, "tables 6 and 8")} reconcile after using their original visit windows and counting people per term.</p></article>
    <article class="dz-panel"><span class="dz-kicker">AstraZeneca · D8110C00001</span><h3>Exact dose split unavailable</h3>
    {grid(["Event", *ARMS], azrows, "Serious events · Final registry follow-up")}
    <p>The {source(a, 1, "sponsor results")} and {source(a, 3, "registry")} agree on these serious-event totals. The release lacks the individual dose and onset data for a 28-day reconstruction. Unlisted nonserious terms may fall below reporting thresholds.</p>
    <p>The {source(a, 8, "six-month report")} includes 50 vaccine and 18 placebo recipients with any serious event after dose 2, and 109 vs 57 after either. This rules out a blanket exclusion of dose 2 from that table.</p>
    <p>An {source(a, 9, "EMA request")} about coronary disease and infarction concerned postmarketing reports. It cannot verify the trial listing.</p></article></div>
    <article class="dz-panel ir-search"><h3>A separate four-event difference at AstraZeneca</h3>
    {grid(["Primary table S2", *ARMS], [[label, *a["table_s2"][key]["events"]] for key, label in [("all", "Published total"), ("nonserious", "Nonserious events"), ("serious", "Serious events")]] + [["Difference", *a["table_s2"]["unreconciled_events"]]])}
    <p>In {source(a, 7, "primary Table S2")}, 5,984 nonserious plus 59 serious placebo events give 6,043, four short of 6,047. This arithmetic assumes the same reporting window and mutually exclusive categories. The table cannot establish which events explain it or whether they involved dose 2.</p></article>
    <div class="dz-callout"><b>Bottom line.</b> The confirmed gap is specific to Moderna’s January response. Its larger safety report included both doses. There is no demonstrated common omission across these three sponsors.</div>
    </section>"""


def summary(m):
    def row(label, fn):
        return [label, *[value for key in SCOPES for value in fn(m[key])]]

    rows = [
        row(label, lambda r, k=k: r[k])
        for k, label in [("rows", "Event rows"), ("people", "People")]
    ]
    rows.extend(row(t, lambda r, t=t: r["term"][t]["rows"]) for t in TERMS)
    rows.extend(
        row(label, lambda r, k=k: r[k])
        for k, label in [
            ("medically_attended", "Medically attended"),
            ("serious", "Serious"),
            ("hospitalized", "Hospitalized"),
            ("life_threatening", "Life-threatening"),
            ("related", "Investigator-related"),
            ("fatal", "Fatal"),
        ]
    )
    for name, prefix in [("onset", "Day "), ("age", "Age "), ("sex", "Sex · ")]:
        rows.extend(
            row(prefix + s, lambda r, k=name, s=s: r[k][s]) for s in m["any"][name]
        )
    return rows


def page():
    m, c, p, a = [read(k) for k in FILES]
    tabs = "".join(
        f'<a href="#{k}">{s}</a>'
        for k, s in [
            ("rows", "The 29 rows"),
            ("why", "Rebuild the filter"),
            ("fda", "FDA follow-up"),
            ("compare", "Other trials"),
            ("data", "Data"),
        ]
    )
    data = "".join(f'<a href="{k}.json" download>{s} ↓</a>' for k, s in FILES.items())
    return f"""<div class="wrap dz ma ev ir">
    <div class="dz-head"><div><span>Regulatory audit · Trial safety</span><h1>{TITLE}</h1></div>
    <div class="dz-links"><a href="../mi-followup/">13 heart attacks</a><a href="counts.csv" download>Export CSV ↓</a><button type="button" data-copy>Copy link</button><button type="button" id="ev-print">Print / PDF</button></div></div>
    <p class="dz-lead">The {source(c, 1, "FDA asked")} for chest pain, chest discomfort and myocardial infarction within 28 days of either injection. {source(c, 3, "Moderna’s reply")} covered only dose 1. Its earlier study report included both doses.</p>
    <div role="navigation" aria-label="Request 45" class="ma-nav">{tabs}</div>
    {gap(m)}{rules(m)}{history(m, c)}{others(p, a)}
    <div class="dz-links" id="data">{link(GIT + "docs/REQUEST_45.md", "Methods & code")}<a href="counts.csv" download>CSV ↓</a>{data}</div></div>"""


def export(dest):
    for k in FILES:
        name = k + ".json"
        (dest / name).write_bytes((ROOT / name).read_bytes())
    m = read("moderna_ir45")
    with (dest / "counts.csv").open("w", encoding="utf-8", newline="") as out:
        w = csv.writer(out)
        w.writerow(
            [
                "Moderna P301 · counts",
                *[scope + "_" + arm for scope in SCOPES for arm in ARMS],
            ]
        )
        w.writerows(summary(m))
