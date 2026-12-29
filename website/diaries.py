"""Evidence behind the Pfizer diary finding, from aggregate exports only."""

import csv
import json
from html import escape as h

from assessments import bar, heading
from synthetic import GIT, link
from trial_day_zero import ROOT, grid, pair, read

TITLE = "When a missing diary says “no”"
FILES = {
    "pfizer_diaries": "Pfizer",
    "pfizer_derivation": "FDA replication",
    "moderna_diaries": "Moderna",
    "az_diaries": "AstraZeneca & England",
}
LABELS = {
    "Pyrexia": "Fever",
    "Myalgia": "Muscle pain",
    "Arthralgia": "Joint pain",
    "Injection site erythema": "Redness",
}
ARMS = ["Pfizer", "Placebo"]


def percent(n, total):
    return f"{100 * n / total:.2f}%" if total else "Unavailable"


def score(n, d):
    return f"<b>{percent(n, d)}</b><small>{n:,} / {d:,}</small>"


def menu(key, title, options):
    items = "".join(
        f'<option value="{h(str(k))}">{h(label)}</option>'
        for k, label in options.items()
    )
    return f'<label>{title}<select name="{key}">{items}</select></label>'


def doses(p):
    return [r for r in p["rows"] if r["age"] == r["sex"] == "All" and r["dose"]]


def overview(p, f):
    ms = p["summary"]
    rows = [
        [label, pair(val)]
        for label, val in [
            ("Completely missed weeks", p["rows"][0]["empty"]),
            ("Eleven negative summaries", p["rows"][0]["negative"]),
            ("Eleven marked not done", p["rows"][0]["not_done"]),
            ("People with negative weeks", p["rows"][0]["people"]),
        ]
    ]
    check = f["negative"]
    return f"""<div class="dy-path">
    <article><span>01 · Scheduled checks</span><strong>{ms["empty_weeks"]:,}</strong><b>Missing weeks</b><p>All ten daily symptoms and temperature missing for seven days.</p></article>
    <article><span>02 · Weekly summary</span><strong>{check["doses"]:,}</strong><b>All symptoms coded “no”</b><p>649 people across 94 sites. The other 249 weeks were marked “not done”.</p></article>
    <article><span>03 · FDA Tables 26–29</span><strong>{check["in_fda_tables"]}</strong><b>Missing weeks counted</b><p>All 7,546 negative entries carried a separate flag for unknown diary data.</p></article></div>
    <div class="dz-selected"><p><b>The negative codes did not lower these published reaction rates.</b> Applying the trial’s analysis rules reproduced all 96 event counts and eight denominators for ages 16 and up. {link("https://www.fda.gov/media/152256/download#page=59", "FDA review")}</p></div>
    <div class="dz-columns"><article class="dz-panel"><h3>Why was the summary negative?</h3>
    <p>Investigators later recorded no fever or pain medication for <b>685 of 686</b> negative weeks, compared with <b>3 of 249</b> weeks marked not done. This link is strong, but the four exceptions rule out a simple one-to-one rule. A medication answer cannot establish symptom absence.</p>
    <p>There were no dated unscheduled symptom or temperature checks that week. In 626 cases a missed-diary deviation also matched. The deviation notes give no individual reason for the gap.</p>
    <p>{link("https://www.fda.gov/media/112581/download#page=5", "FDA dataset guidance")} recommends leaving occurrence blank in its flat reporting model when measurements are missing and none is positive. We could not verify the original coding rule or an agreed exception.</p></article>
    <article class="dz-panel"><h3>Follow the records</h3>
    {grid(["Pfizer C4591001", "Vaccine vs placebo"], rows)}
    <p><b>{check["participant_scope"]}</b> weeks met the participant criteria for the FDA tables. Of those, {check["arm_dose_scope"]} met the arm and dose criteria. None passed the known-data check. {check["participants_with_other_dose_counted"]} people contributed data for another dose.</p>
    <p>{link("https://phmpt.org/wp-content/uploads/2022/07/125742_S1_M5_5351_c4591001-interim-mth6-sap.pdf#page=48", "Statistical plan")} · {link("https://phmpt.org/wp-content/uploads/2022/03/125742_S1_M5_c4591001-A-adrg.pdf#page=38", "Analysis guide")} · <a href="pfizer_derivation.json">Verify the 96 counts</a></p></article></div>"""


def group_table(p):
    rows = []
    for r in p["rows"]:
        if sum([bool(r["dose"]), r["age"] != "All", r["sex"] != "All"]) != 1:
            continue
        name = (
            "Dose " + str(r["dose"])
            if r["dose"]
            else {"F": "Female", "M": "Male"}.get(r["sex"], r["age"])
        )
        rows.append(
            [
                name,
                *[f"{n:,} / {d:,}" for n, d in zip(r["negative"], r["n"], strict=True)],
            ]
        )
    return grid(["Group", *ARMS], rows)


def cohort(p):
    bands = {r["age"]: r["age"] for r in p["rows"]}
    filters = (
        menu("dose", "Injection", {0: "Both doses", 1: "Dose 1", 2: "Dose 2"})
        + menu("age", "Age", bands)
        + menu("sex", "Sex", {"All": "All", "F": "Female", "M": "Male"})
        + menu(
            "outcome",
            "Reaction",
            {k: LABELS.get(k, k) for k in p["rows"][0]["outcomes"]},
        )
    )
    outcomes = []
    for r in doses(p):
        a = r["outcomes"]["Any reaction"]
        for label, n, d in [
            ("Known", a["yes"], r["known"]),
            (
                "If coded no",
                a["yes"],
                [n + extra for n, extra in zip(r["known"], r["negative"], strict=True)],
            ),
            ("Complete", a["complete"], r["complete"]),
        ]:
            outcomes.append(
                [
                    f"Dose {r['dose']} · {label}",
                    *[score(x, y) for x, y in zip(n, d, strict=True)],
                ]
            )
    return f"""<section class="dy-page" id="recalculate">
    {heading("01 · Pfizer calculator", "Who was affected?", "Each week starts on injection day. One person can contribute a week after each dose. The filters below cover all 12,338 monitored people aged 12 and up, a broader population than the FDA tables.")}
    <div class="dy-select">{filters}<button type="button" id="dy-reset">Reset</button></div>
    <div class="dy-live" aria-live="polite">
    <div class="dz-selected" id="dy-n"></div>
    <div class="dz-columns"><article class="dz-panel"><h3>Missing weeks coded negative</h3>
    <p>Bars show the share of all monitored weeks in the selected group. Counts give weeks / monitored weeks. Each age, dose or sex breakdown keeps the other two filters fixed.</p>
    <div id="dy-groups"></div></article>
    <article class="dz-panel"><h3 id="dy-rate-title">Reaction rates</h3>
    <p>Each pair compares the same outcome under a different rule. The top pair uses everyone with a known diary response.</p>
    <div id="dy-rates"></div></article></div></div>
    <div class="dy-fixed dz-columns"><article class="dz-panel"><h3>All-negative weeks / monitored weeks</h3>{group_table(p)}</article>
    <article class="dz-panel"><h3>Any reaction by diary coverage</h3>{grid(["Week", *ARMS], outcomes)}
    <p>Known requires at least one symptom or temperature response. Complete requires all 77. The hypothetical “if coded no” row adds the 686 missed weeks to the denominator as symptom-free.</p></article></div>
    <p class="dz-fine"><b>Incomplete weeks matter too.</b> In the full group, {sum(p["summary"]["partial_with_gap"]):,} weeks included a missed day and some responses. {sum(p["summary"]["partial_all_negative"]):,} had all-negative summaries. A missed day could hide a reaction. Participants with complete records can differ from other participants.</p>
    <details><summary>How the calculator handles missing data</summary>
    <p>Known uses the weekly summary if any daily symptom or temperature data exist. Daily only uses scheduled symptom entries and temperatures of at least 38 °C. Eleven positive symptom summaries had no corresponding scheduled positive. All scheduled positives appeared in the summaries.</p>
    <p>The hypothetical negative rule adds the affected weeks as symptom-free. Complete requires all 77 responses. The range uses every monitored week, first keeping recorded positives only, then assuming every incomplete week without a recorded reaction also had one. It is a stress test, not a confidence interval. For a single symptom this deliberately broad upper limit also allows gaps in other items.</p></details></section>"""


def log_section(p):
    log = p["log"]
    rows = []
    for row in log["all_dosed"]:
        for label, key in [
            ("Any AE", "any"),
            ("Serious AE", "serious"),
            ("Any AE after time check", "known_prior_removed"),
        ]:
            rows.append(
                [
                    f"{row['dose']} · {label}",
                    *[
                        score(n, total)
                        for n, total in zip(row[key], row["n"], strict=True)
                    ],
                ]
            )
    terms = sorted(
        [(LABELS.get(k, k), n) for k, n in log["terms"].items() if n],
        key=lambda item: -item[1],
    )
    bars = "".join(
        f'<div class="ma-bar"><span>{h(label)}</span>{bar(n, terms[0][1], "#007566")}<b>{n}</b></div>'
        for label, n in terms
    )
    by_dose = grid(
        ["Dose and status", *ARMS],
        [
            [
                f"{r['dose']} · {label}",
                *[score(x, n) for x, n in zip(r[key], r[den], strict=True)],
            ]
            for r in doses(p)
            for label, key, den in [
                ("Negative", "ae_in_negative", "negative"),
                ("Not done", "ae_not_done", "not_done"),
                ("Known", "ae_known", "known"),
            ]
        ],
    )
    return f"""<section id="events" class="dy-page">
    {
        heading(
            "02 · Pfizer safety records",
            "What did the separate adverse-event log show?",
            "The diary asks about specific reactions. Staff can record other events separately. An event in the same week does not prove a diary response or a causal link.",
        )
    }
    <div class="dz-columns"><article class="dz-panel"><h3>Inside the 686 negative weeks</h3>
    <p>Days 0–6 included <b>84 adverse-event entries across 38 weeks</b>. Here each week counts once per row. <a href="../pfizer-events/">See symptoms, timing and official safety counts ↗</a></p>
    {
        grid(
            ["Weeks with an event", *ARMS],
            [
                [
                    label,
                    *[
                        score(x, t)
                        for x, t in zip(n, p["rows"][0]["negative"], strict=True)
                    ],
                ]
                for label, n in [
                    ("Any separate AE", p["rows"][0]["ae_in_negative"]),
                    ("Term matches a symptom", p["rows"][0]["matched_in_negative"]),
                    ("Assessed as related", p["detail"]["negative"]["related"]),
                    ("Grade 3 or higher", p["detail"]["negative"]["grade_3_plus"]),
                    ("Serious", log["serious"]),
                ]
            ],
        )
    }
    <p>The two serious events were an acute myocardial infarction and a fall. One occurred in each arm. Investigators assessed both as unrelated. Severity describes intensity. Seriousness concerns outcomes such as hospitalization.</p>
    <p>Of 39 day-zero entries, four had uncertain ordering and none had a known time before injection.</p></article>
    <article class="dz-panel"><h3>All dosed participants · days 0–6</h3>
    <p>These counts include people outside the diary subset. Each participant counts once per dose if an adverse event began in that week.</p>
    {grid(["Dose · event", *ARMS], rows)}
    <p>The time check drops known earlier events on injection day. Undated onsets are omitted. We stop at each participant’s blinded endpoint. Twenty first-dose and 39 second-dose windows ended before day six.</p></article></div>
    <div class="dz-columns"><article class="dz-panel"><h3>Which symptoms also appeared?</h3>
    <p>These {
        sum(log["terms"].values())
    } event entries in 29 weeks matched a diary symptom by coded term. Multiple events can occur in one week. A fever code alone cannot establish the measured temperature.</p>{
        bars
    }</article>
    <article class="dz-panel"><h3>Separate reports by diary status</h3>
    <p>Each cell counts weeks with an adverse event / monitored weeks. Negative and not done refer only to the 935 completely missed weeks.</p>{
        by_dose
    }
    <p>A symptom might appear in the separate log when staff cannot collect a diary. Differences across these groups cannot tell us whether people with missing diaries had more symptoms.</p></article></div>
    <p class="dz-callout"><b>Do not add these rates.</b> The separate log excludes the reaction category and medication errors. Different reporting rules apply inside and outside the diary subset. The 29 overlapping weeks with a similar symptom term warrant source review. No missing diary answer was filled from the log.</p></section>"""


def trials(m, a):
    rows = [
        [
            f"{r['dose']} · {'Moderna' if r['arm'] == m['order'][0] else 'Placebo'}",
            score(r["positive"], r["evaluable"]),
            score(r["complete_positive"], r["complete"]),
        ]
        for r in m["rows"]
    ]
    azrows = [
        [
            f"{'1' if r['dose'] == 'first' else '2'} · {r['domain']}",
            *[
                score(n, total)
                for n, total in zip(r["events"], r["analyzed"], strict=True)
            ],
        ]
        for r in a["rows"]
        if r["dose"] != "any"
    ]
    return f"""<section id="other-trials">
    {heading("03 · Other trials", "Did the same pattern appear elsewhere?", "Moderna distinguishes the clinic check from the home diary. AstraZeneca’s tables show how many people contributed to each analysis. These definitions differ across trials.")}
    <div class="dz-columns"><article class="dz-panel"><h3>Moderna · no match among 123 empty weeks</h3>
    <p>Of 240 doses with no home responses, 117 had clinic responses. Those explain all 111 grade-zero summaries. Among the 123 with neither, 122 had no summary and one had a positive investigator assessment.</p>
    {grid(["Dose · arm", "Any reaction", "Complete home diary"], rows)}
    <p>Each cell shows reactions / assessed doses. All 59,586 in-scope summary grades agreed with the underlying grades.</p></article>
    <article class="dz-panel"><h3>AstraZeneca · individual linkage unavailable</h3>
    <p>Responses / analyzed participants. The gap between recipients and those analyzed does not tell us who submitted a partial diary or how individual blanks were handled.</p>
    {grid(["Dose · category", "AZD1222", "Placebo"], azrows)}
    <p>For systemic reactions after dose two, 141 vaccine and 63 placebo recipients were outside the denominator. Giving every omitted placebo recipient a reaction and no omitted vaccine recipient one still leaves a 4.99 percentage point difference. Partial diaries remain unresolved.</p></article></div></section>"""


def hospitals(p, a):
    k = p["korea"]
    korea = grid(
        ["Incheon · staff", "Dose 1", "Dose 2"],
        [
            [
                LABELS.get(key, key),
                *[score(n, total) for n, total in zip(v, k["responses"], strict=True)],
            ]
            for key, v in k["reports"].items()
        ],
    )
    d = a["hospital"]
    selectors = menu(
        "population",
        "England · cohort",
        {i: r["label"] for i, r in enumerate(d["strata"])},
    ) + menu("injection", "Dose", {2: "Dose 2", 1: "Dose 1", 3: "Booster"})
    fixed = []
    for group in [d["strata"][0], d["strata"][6]]:
        for r in group["rows"]:
            if r["dose"] != 2:
                continue
            val = (
                f"{r['estimate']} ({r['low']}–{r['high']})"
                if r["estimate"] is not None
                else "Unavailable"
            )
            fixed.append([group["label"], r["product"], val])
    return f"""<section class="dy-page" id="hospital">
    {heading("04 · After rollout", "What did hospitals record?", "These studies are independent of the trial. A Korean survey measured symptoms in staff. English hospital and death records captured a specific serious outcome. Neither can fill in missing trial diaries.")}
    <div class="dz-columns"><article class="dz-panel"><h3>Seven days after Pfizer · South Korea</h3>
    <p>At Inha University Hospital, 1,876 of 2,498 staff responded after dose one and 1,840 of 2,493 after dose two. A single day could qualify. The table shows counts per responding staff member.</p>{korea}
    <p>Staff were aged 20–65 and 76.6% were women. The survey had no placebo group. Two people visited emergency care for severe local pain after dose two. The paper reports no resulting admission for those visits.</p>
    <p>Table 2 supports 24.7% fever after dose two. The discussion says 16.0%. We used the counts by grade.</p>
    <p>{link(p["sources"][next(i for i, s in enumerate(p["sources"]) if "Inha" in s["title"])]["url"], "Study and response criteria")}</p></article>
    <article class="dz-panel"><h3>Myocarditis · England</h3><p>First hospital admission or death involving myocarditis in <b>days 1–28</b>. Bars show estimated excess events per million people with 95% confidence intervals.</p>
    <div class="dy-select">{selectors}</div><div class="dy-live" id="dy-hospital" aria-live="polite"></div>
    <div class="dy-fixed">{grid(["Dose 2", "Product", "Per million"], fixed)}</div>
    <p>{h(d["missing"])}</p><p><b>Day 0 unavailable.</b> {h(d["day0"])}</p>
    <p>{link("https://doi.org/10.1161/CIRCULATIONAHA.122.059970", "Patone et al. · Tables 3 and 4")}</p>
    </article></div>
    <p class="dz-callout">{h(d["context"])} People received different vaccines at different times. Positive tests before and after vaccination refer to this vaccinated cohort. A positive test captures only detected infections. The estimates cannot rank products as if randomly assigned.</p>
    <details><summary>Discrepancies in the hospital papers</summary><p>{h(" ".join(d["limits"][3:]))}</p>
    <p>In the Korean survey, Table 2 defines fever from 38 °C. Its four severity counts after dose two sum to 454 (332 + 96 + 25 + 1), or 24.7% of 1,840 respondents. We use that figure. The discussion gives 16.0% without reconciling the two figures.</p></details></section>"""


def page():
    p, f, m, a = [read(key) for key in FILES]
    tabs = "".join(
        f'<a href="#{key}">{label}</a>'
        for key, label in [
            ("recalculate", "Dose, age & sex"),
            ("events", "Adverse events"),
            ("other-trials", "Other trials"),
            ("hospital", "Hospital studies"),
        ]
    )
    data = "".join(
        f'<a href="{name}.json" download>{label} ↓</a>' for name, label in FILES.items()
    )
    payload = json.dumps(
        {"weeks": p["rows"], "hospital": a["hospital"]["strata"]},
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c")
    return f"""<div class="wrap dz ma dy">
    <div class="dz-head"><div><span>Pfizer C4591001 · Seven-day safety audit</span><h1>{TITLE}</h1></div>
    <div class="dz-links"><a href="../pfizer-events/">Trace 84 events ↗</a><a href="../missing-assessments/">Deaths audit</a><a href="diaries.csv" download>Export CSV ↓</a><button type="button" data-copy>Copy link</button><button type="button" id="dy-print">Print / PDF</button></div></div>
    <p class="dz-lead">We traced Pfizer’s 686 negative summaries from the daily symptom records to the FDA’s published tables. One week means the seven days starting on the date of one injection.</p>
    <div role="navigation" aria-label="Diary analysis" class="ma-nav">{tabs}</div>
    {overview(p, f)}{cohort(p)}{log_section(p)}{trials(m, a)}{hospitals(p, a)}
    <div class="dz-panel ma-method"><h3>Reproduce the analysis</h3><p>Each download contains aggregate counts, definitions and source links. The CSV covers every Pfizer filter combination. Combined doses count weeks. Only the people column counts a participant once across doses.</p>
    <div class="dz-links">{link(GIT + "docs/DIARY_AUDIT.md", "Methods & code")}{data}</div></div>
    <script type="application/json" id="dy-data">{payload}</script></div>"""


def export(dest):
    for name in FILES:
        file = name + ".json"
        (dest / file).write_bytes((ROOT / file).read_bytes())
    p = read("pfizer_diaries")
    with (dest / "diaries.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out)
        keys = [k for k, v in p["rows"][0].items() if isinstance(v, list)]
        names = list(p["rows"][0]["outcomes"]["Any reaction"])
        writer.writerow(
            [
                "dose",
                "age",
                "sex",
                "arm",
                "outcome",
                *keys,
                *["outcome_" + n for n in names],
            ]
        )
        for r in p["rows"]:
            for name, counts in r["outcomes"].items():
                for i, arm in enumerate(ARMS):
                    writer.writerow(
                        [
                            r["dose"] or "Both",
                            r["age"],
                            r["sex"],
                            arm,
                            name,
                            *[r[k][i] for k in keys],
                            *[counts[k][i] for k in names],
                        ]
                    )
