"""Heart attacks from day zero. Render public aggregates only."""

import csv
from html import escape as h

from assessments import bar, heading
from events import switch
from lens.trial_comparison import estimate, rate_ratio
from synthetic import GIT, link
from trial_day_zero import ROOT, grid, pair, read

TITLE = "Heart attacks from day 0"
FILES = {
    "pfizer_mi": "Pfizer",
    "moderna_mi": "Moderna",
    "az_mi": "AstraZeneca",
    "pfizer_mi_cases": "Case checks",
}
WINDOWS = {
    "d0": "Day 0",
    "d6": "Days 0–6",
    "d13": "Days 0–13",
    "d27": "Days 0–27",
    "d55": "Days 0–55",
    "blind": "Full blinded",
}
OUTCOMES = {"people": "Any MI code", "serious": "Serious MI", "fatal": "Fatal MI"}
MODES = {**OUTCOMES, "wording": "Review wording"}
LAST = {
    "d0": "Day 0",
    "d1_6": "Days 1–6",
    "d7_27": "Days 7–27",
    "d28plus": "Day 28+",
    "total": "Total",
}
PF = "https://www.fda.gov/media/152256/download#page="
MOD = "https://www.fda.gov/media/156342/download#page="
SUM = "https://phmpt.org/wp-content/uploads/2021/12/STN-125742_0_0-Section-2.7.4-summary-clin-safety.pdf#page=284"
REG = "https://www.clinicaltrialsregister.eu/ctr-search/trial/2020-005226-28/results"
LONG = "https://pmc.ncbi.nlm.nih.gov/articles/PMC11359581/"
ARMS = ["Vaccine", "Placebo"]


def number(x):
    return f"{x:,.1f}" if x else "0"


def limits(ns):
    return "–".join(number(x) for x in ns)


def flow(p, m, a):
    cards = ""
    for d, name in [(p, "Pfizer"), (m, "Moderna")]:
        w = d["windows"]["blind"]
        cards += f"""<article><span>{name} · blinded</span>
        <strong>{pair(w["people"])}</strong><b>People with an MI code</b>
        <p>{pair(w["serious"])} serious · {pair(w["fatal"])} fatal</p></article>"""
    return f"""<section class="ev-flow" aria-label="Three trials, vaccine versus placebo">{cards}
    <article><span>AstraZeneca · registry</span><strong>{pair(a["events"])}</strong><b>Serious event records</b>
    <p>Two codes · patient overlap unknown</p></article></section>
    <div class="dz-selected"><p><b>Read each pair as vaccine vs placebo.</b> Pfizer and Moderna count people by original assignment after at least one dose. AstraZeneca counts records by product received, with roughly twice as many vaccine recipients. These trials have different follow-up periods.</p></div>"""


def cases(c):
    assert (
        c["checked"] == 2
        and c["history_checked"]
        and c["both_hospitalized"]
        and c["both_resolved"]
    )
    heart, fall = c["heart_attack"], c["fall"]
    return f"""
    <section id="cases">
    {heading("01 · The two Pfizer hospitalizations", "Which injection came before each event?", "Both participants were men in their seventies. Each had a completely missed diary week with a negative weekly summary. Both events were recorded separately, marked unrelated by investigators and later coded resolved.")}
    <div class="dz-columns">
    <article class="dz-panel mi-case"><span class="dz-kicker">Pfizer · Dose 2 · Grade 3</span><h3>Heart attack</h3>
    <strong>≈ {heart["rough_hours"]} hours</strong><small>Next calendar day · BNT162b2</small>
    <p>Staff recorded a non-ST-elevation heart attack (NSTEMI). The investigator attributed it to three-vessel coronary disease. The medical history also documents hypertension, high cholesterol and type 2 diabetes.</p>
    <p><b>What can we verify?</b> Coronary disease was already documented. The same minute appears for onset and resolution. It does not tell us how long the illness lasted. These files cannot rule a contributing trigger in or out.</p></article>
    <article class="dz-panel mi-case"><span class="dz-kicker">Placebo · Dose 2 · Grade 2</span><h3>Fall</h3>
    <strong>≈ {fall["rough_hours"]} hours</strong><small>Next calendar day · Saline placebo</small>
    <p>Both initial injections were placebo. Active vaccination came later. The reason given for the fall simply repeats “fall”. The separate facial injury record lists low blood pressure as the alternative explanation.</p>
    <p><b>What can we verify?</b> Low blood pressure, muscle fatigue and arthritis were in the history. No blood pressure measurement at the time or detailed account of the fall was available in the profile.</p></article></div>
    <div class="dz-callout"><b>Timing and attribution.</b> Elapsed hours use the recorded clocks. A trial label of day 2 counts the injection as day 1. The profiles document the investigators’ judgments. We could not independently adjudicate either case. {link(c["sources"][1]["url"], "WHO guidance")} · <a href="../pfizer-events/">All 84 events ↗</a></div></section>"""


def outcome_panel(trials, win, metric):
    entries = []
    for name, d in trials:
        w = (d["sensitivity"]["wording"] if metric == "wording" else d)["windows"][win]
        ns = d["n"]
        counts = w["people" if metric == "wording" else metric]
        est = estimate(counts, ns)
        rates = [est[k] * 100000 for k in ("vaccine", "placebo")]
        entries.append((name, ns, counts, est, rates, w, d["cutoff"]))
    scale = max(1, max(max(v[4]) for v in entries))
    cards = ""
    for name, ns, counts, est, rates, w, cutoff in entries:
        rows = ""
        for i, arm in enumerate(ARMS):
            color = ["#08796c", "#5263a9"][i]
            rows += f"""<div class="mi-bar ev-c{i}"><span>{arm}</span><b>{counts[i]} / {ns[i]:,}</b><strong>{number(rates[i])}</strong>{bar(rates[i], scale, color)}</div>"""
        lo, diff, hi = (
            est[key] * 100000
            for key in ["difference_low", "difference", "difference_high"]
        )
        coverage = (
            f"{pair(w['through'])} reached the last day of the window."
            if w["through"]
            else f"Blinded follow-up ends individually. Data cutoff {h(cutoff)}."
        )
        cards += f"""<article class="dz-panel"><h3>{name}</h3>
        <div class="mi-key"><span>Arm</span><span>People / dosed</span><span>Per 100k</span></div>{rows}
        <p><b>Difference per 100,000</b> {diff:+.1f} <small>(95% CI {lo:+.1f} to {hi:+.1f})</small></p><p>{coverage}</p></article>"""
    return f'<div data-endpoint="{metric}" class="dz-columns mi-cards">{cards}</div>'


def comparison(trials):
    interactive = ""
    for k in WINDOWS:
        panels = "".join(outcome_panel(trials, k, metric) for metric in MODES)
        interactive += f'<div data-window="{k}">{panels}</div>'
    tables = ""
    for name, d in trials:
        rows = []
        for key, label in WINDOWS.items():
            w = d["windows"][key]
            rows.append([label, *[pair(w[k]) for k in OUTCOMES]])
        tables += f'<article class="dz-panel"><h3>{name} · {pair(d["n"])} dosed</h3>{grid(["After dose 1", "Any MI", "Serious", "Fatal"], rows)}</article>'
    stats = []
    for name, d in trials:
        w = d["windows"]["blind"]
        rates = [
            count * 365.25 * 100000 / t
            for count, t in zip(w["people"], w["person_days"], strict=True)
        ]
        rr, lo, hi = rate_ratio(w["people"], w["person_days"])
        stats.append(
            [
                name,
                pair([round(n / 365.25) for n in w["person_days"]]),
                " vs ".join(map(number, rates)),
                f"<b>{rr:.2f}</b> ({lo:.2f}–{hi:.2f})",
            ]
        )
    return f"""
    <section id="compare" class="ma-page">
    {heading("02 · Day-zero comparison", "How many people had a reported heart attack?", "Start with the first injection date and include every day through the selected endpoint. We count each person once per category. Serious and fatal categories can overlap. A fatal MI is an event recorded with a fatal outcome.")}
    <div class="mi-interactive">
    <div class="mi-pickers">{switch("window", "Days from first injection", [(k, WINDOWS[k]) for k in ["blind", "d0", "d6", "d13", "d27", "d55"]])}{switch("endpoint", "Event category", MODES.items())}</div>
    <p class="mi-caption">Bars show people with a recorded event per 100,000 dosed in each arm, using a common scale for the current selection. The difference is vaccine minus placebo. <b>Review wording</b> removes one old Pfizer infarction and includes one Moderna heart attack reported under a broader code. This changes the charts only.</p>
    <div aria-live="polite">{interactive}</div></div>
    <div class="mi-print"><p>Recorded cases per 100,000 dosed during blinded follow-up. The difference is vaccine minus placebo. <b>Review wording</b> removes one old Pfizer infarction and includes one Moderna heart attack reported under a broader code. This changes the charts only.</p>{outcome_panel(trials, "blind", "people")}</div>
    <div class="dz-columns mi-tables">{tables}</div>
    <div class="dz-selected"><p><b>Day 0 stays in every window.</b> Neither trial recorded an MI on days 0–6 after dose 1. The Pfizer hospitalization above occurred one day after dose 2. It enters the first-dose count on day 22. <a href="#az">Why AstraZeneca has no matching timeline ↓</a></p></div>
    <article class="dz-panel ev-spaced mi-time"><h3>Does accounting for time under observation change the comparison?</h3>
    <p>Each person contributes days through their first MI or the end of blinded follow-up, whichever comes first. The rates below use that time, unlike the crude counts per 100,000 dosed.</p>
    {grid(["Trial", "Person-years", "MI per 100k person-years", "Rate ratio (95% CI)"], stats)}
    <p>Both intervals include 1, the value for equal rates. With so few events, the data remain compatible with lower or higher rates. These rates summarize follow-up and do not predict a year of risk for an individual.</p></article>
    </section>"""


def timing(trials):
    cards = ""
    for name, d in trials:
        rows = [
            [label, *[pair(d["by_dose"][str(i)][key]["events"]) for i in [1, 2]]]
            for key, label in LAST.items()
        ]
        cards += f"""<article class="dz-panel"><h3>{name} · time since last dose</h3>
        <p>Each cell shows vaccine vs placebo records. {pair(d["second_doses"])} participants received dose 2 during blinded follow-up.</p>
        {grid(["Onset", "Dose 1", "Dose 2"], rows)}</article>"""
    moderna = trials[1][1]
    sub = estimate(moderna["by_dose"]["2"]["d7_27"]["people"], moderna["second_doses"])
    cross = []
    for name, d in trials:
        z = d["post_unblinding"]
        cross.append(
            [
                name,
                pair(d["windows"]["blind"]["people"]),
                pair(z["people"]),
                pair(d["through_release"]["people"]),
            ]
        )
    return f"""
    <section id="timing" class="ma-page">
    {heading("03 · Dose timing", "What changes if the clock restarts at dose 2?", "Each event is assigned to the latest injection on or before its onset. The first column stops at dose 2. A later injection starts a new day 0. No early days are skipped.")}
    <div class="dz-columns">{cards}</div>
    <div class="dz-selected"><p><b>Two different 28-day questions.</b> Through day 27 from the first dose, Pfizer had 2 vs 3 people with an MI and Moderna had 1 vs 2. Within 28 days of <b>either</b> blinded dose, Pfizer had 3 vs 4 and Moderna had 5 vs 2. The Moderna either-dose count agrees with the {link(MOD + "76", "FDA review, p. 76")}. </p></div>
    <p class="mi-observation"><b>Moderna, days 7–27 after dose 2.</b> Among second-dose recipients there were 4 reports in 14,727 assigned vaccine vs 0 in 14,635 assigned placebo. The crude difference was {sub["difference"] * 100000:.1f} per 100,000 (95% CI {sub["difference_low"] * 100000:.1f} to {sub["difference_high"] * 100000:+.1f}). This is an exploratory comparison among second-dose recipients with varying follow-up.</p>
    <article class="dz-panel ev-spaced"><h3>What happened after unblinding?</h3>
    <p>These are people by <b>original assignment</b>. Everyone who crossed over from placebo to vaccine remains in the second column of each pair. The last column runs through March 13, 2021 for Pfizer and May 4, 2021 for Moderna.</p>
    {grid(["Trial", "Blinded", "After unblinding", "Through release"], cross)}
    <p><b>All nine later cases in the original placebo arms followed active vaccination.</b> These occurred among {trials[0][1]["post_unblinding"]["n_crossover"][1]:,} Pfizer and {trials[1][1]["post_unblinding"]["n_crossover"][1]:,} Moderna placebo recipients who crossed over. Within 28 days of a crossover dose there were {trials[0][1]["post_unblinding"]["within_0_27_of_crossover_dose"][1]} and {trials[1][1]["post_unblinding"]["within_0_27_of_crossover_dose"][1]} cases respectively.</p>
    <p>After crossover, the original placebo arm no longer serves as an unvaccinated control. Follow-up and timing also differ. Four of the later Moderna placebo-arm reports began after the March 2021 blinded cutoff. The later counts cannot establish a change in risk.</p><div class="dz-links"><a href="../mi-followup/">Investigate all 13 cases and FDA request 45 →</a></div></article>
    <div class="dz-callout"><b>A different Pfizer case.</b> An investigator considered an infarction 71 days after dose 2 possibly related. FDA reviewers disagreed because of the interval. This was an open-label event, separate from the next-day case above. {link(PF + "75", "FDA review, p. 75")}</div>
    </section>"""


def review(p, m):
    sources = [r["url"] for r in m["sources"]]
    registry = next(s for s in sources if "clinicaltrials.gov" in s)
    table = []
    for label, key in [
        ("ST elevation", "STEMI"),
        ("Non-ST elevation", "NSTEMI"),
        ("Other acute", "other_acute"),
        ("Generic MI", "generic"),
        ("Old MI", "old"),
    ]:
        table.append([label, pair(p["subtypes"][key]), pair(m["subtypes"][key])])
    return f"""<section id="coding" class="ma-page">
    {heading("04 · Record checks", "Did the reports tell the same story?", "We counted both preferred terms, acute myocardial infarction and myocardial infarction. Cardiac arrest, myocarditis and chest pain alone do not identify a heart attack.")}
    <div class="dz-columns"><article class="dz-panel"><h3>What the diagnosis codes say</h3>
    <p>Each pair counts people by vaccine vs placebo in blinded follow-up. The labels come from the trial records. They do not independently confirm the diagnosis.</p>
    {grid(["MI type", "Pfizer", "Moderna"], table)}
    <p>One Pfizer placebo record describes an old infarction. Removing that record leaves <b>10 vs 11</b>. Restricting to serious events gives <b>10 vs 10</b>.</p>
    <p>{link(PF + "104", "FDA Table 44")} reproduces the Pfizer counts. The vaccine header says BNT162b1 while the table filter specifies BNT162b2.</p></article>
    <article class="dz-panel"><h3>Pfizer · the recovery statement</h3>
    <p>Pfizer also searched for acute coronary syndrome and coronary artery occlusion. This broader search gives <b>11 vs 17 records in 11 vs 15 people</b>. It mixes diagnoses, so it remains separate.</p>
    <p>Pfizer’s {link(SUM, "clinical safety summary, p. 284")} describes all vaccine-arm cases in that search as resolved. Ten were coded resolved. One was still coded recovering, without an end date, in the event file, analysis file and both supplementary versions.</p>
    <p>A later recovery is possible. The four files do not establish it. This discrepancy concerns a different case from the next-day hospitalization.</p></article></div>
    <div class="dz-columns"><article class="dz-panel"><h3>Moderna · later registry counts</h3>
    <p>One serious report coded as acute coronary syndrome explicitly describes an NSTEMI. Counting it gives <b>12 vs 15</b> people. A separate nausea report mentions an MI already counted.</p>
    <p>The later registry also changes some serious counts. Each row gives vaccine vs placebo.</p>
    {grid(["Serious term", "March 2021", "Registry"], [[h(term), pair(m["terms"][term]["serious"]), pair(m["verification"]["registry"][term])] for term in m["terms"]])}
    <p>Follow-up or classification updates could change these values. The {link(registry, "registry")} cannot identify overlap between these terms.</p></article>
    <article class="dz-panel"><h3>Deaths and attribution</h3>
    <p><b>Blinded MI records with a fatal outcome</b> affected 0 vs 2 Pfizer participants and 2 vs 4 Moderna participants. A separate Pfizer placebo recipient with an MI died with another fatal event recorded.</p>
    <p>Attribution is a different field. In the blinded Moderna data, the one infarction judged related was in the placebo arm, outside the 28-day window. These labels reflect investigators’ assessments.</p>
    <p><a href="../trial-day-zero/">Check all-cause mortality and follow-up ↗</a></p></article></div></section>"""


def astra(a):
    rows = [
        [h(z["term"]), pair(z["events"]), pair(z["deaths"]), pair(z["related"])]
        for z in a["terms"]
    ]
    rows.append(["Across both terms", pair(a["events"]), pair(a["deaths"]), "1 vs 0"])
    bars = ""
    for i, ns in enumerate(a["risk_bounds_per_100k"]):
        low, high = ns
        bars += f'<div class="mi-range ev-c{i}"><span>{ARMS[i]}</span><b>{limits(ns)}</b><svg width="100%" height="12" aria-hidden="true"><rect width="100%" height="12" rx="6" fill="#e7eeef"/><rect x="{low / 2}%" width="{(high - low) / 2}%" height="12" rx="6" fill="currentColor"/></svg></div>'
    return f"""<section id="az" class="ma-page">
    {heading("05 · AstraZeneca · D8110C00001", "What can we recover from the registry?", "The final safety table groups 21,587 vaccine and 10,793 placebo recipients by product received. It supplies serious event counts for two terms. We could not recover individual onset dates or a complete count of nonserious heart attacks.")}
    <article class="dz-panel"><h3>39 vs 17 serious heart attack records</h3>
    <p>Pairs show vaccine vs placebo. Death counts refer to the specific diagnostic terms. Related means the event was judged treatment-related.</p>
    {grid(["Serious term", "Events", "Deaths", "Related"], rows)}
    <p>One vaccine-arm event was classified as related. Neither arm had an MI death classified as related. The {link(REG, "EU registry")} and {link(LONG, "two-year report")} do not supply a common day-by-day comparison.</p></article>
    <div class="dz-columns"><article class="dz-panel"><h3>How many different people?</h3>
    <p>If both terms can apply to the same person, the number with a serious MI could range from 27–39 in the vaccine arm and 10–17 in placebo.</p>
    {bars}
    <p>Bars show possible counts per 100,000 recipients, from complete overlap to none. These are arithmetic bounds, not confidence intervals. The corresponding risk ratio ranges from 0.79 to 1.95 before allowing for sampling uncertainty.</p>
    <p>Four placebo-assigned participants received the vaccine. Reassigning those people could widen the bounds further.</p></article>
    <article class="dz-panel"><h3>Why no day 0 curve?</h3>
    <p>The registries label these events as blinded. Yet adding all 732 serious terms gives <b>1,492 vs 629</b> records, exactly the full-study figures. Those include 622 vs 449 events after outside vaccination.</p>
    <p>That mismatch prevents a confident assignment of the MI rows to blinded follow-up. At the {link(a["sources"][3]["url"], "earlier blinded cutoff")}, the fatal event list names no infarctions, with one unspecified death in each arm. The complete MI count is unavailable.</p>
    <p>The original dated adverse-event records and crossover dates would allow the same calculation used for Pfizer and Moderna.</p></article></div></section>"""


def page():
    p, m, a, c = [read(key) for key in FILES]
    trials = [("Pfizer", p), ("Moderna", m)]
    tabs = "".join(
        f'<a href="#{key}">{label}</a>'
        for key, label in [
            ("cases", "Heart attack & fall"),
            ("compare", "Compare arms"),
            ("timing", "Dose timing"),
            ("coding", "Record checks"),
            ("az", "AstraZeneca"),
            ("downloads", "Data"),
        ]
    )
    data = "".join(
        f'<a href="{name}.json" download>{label} ↓</a>' for name, label in FILES.items()
    )
    return f"""<div class="wrap dz ma ev mi">
    <div class="dz-head"><div><span>Trial safety · Myocardial infarction</span><h1>{TITLE}</h1></div>
    <div class="dz-links"><a href="../mi-followup/">13 cases in detail ↗</a><a href="../pfizer-events/">84-event audit</a><a href="heart-attacks.csv" download>Export CSV ↓</a><button type="button" data-copy>Copy link</button><button type="button" id="ev-print">Print / PDF</button></div></div>
    <p class="dz-lead">The heart attack occurred after Pfizer dose 2. The fall occurred after placebo dose 2. Here’s how those cases fit into the full trial records for heart attacks, also called myocardial infarctions (MI).</p>
    <div role="navigation" aria-label="Heart attack audit" class="ma-nav">{tabs}</div>
    {flow(p, m, a)}{cases(c)}{comparison(trials)}{timing(trials)}{review(p, m)}{astra(a)}
    <article id="downloads" class="dz-panel ev-spaced"><h3>Reproduce the counts</h3>
    <p>Download the aggregate data, follow-up checks, source references and code. Rates use recorded person-time. Missing reports and early exits could affect comparisons.</p>
    <div class="dz-links">{link(GIT + "docs/HEART_ATTACKS.md", "Methods & code")}<a href="heart-attacks.csv" download>CSV ↓</a>{data}</div></article></div>"""


def export(dest):
    for name in FILES:
        file = name + ".json"
        (dest / file).write_bytes((ROOT / file).read_bytes())
    with (dest / "heart-attacks.csv").open("w", encoding="utf-8", newline="") as out:
        w = csv.writer(out)
        w.writerow(
            [
                "trial",
                "product",
                "basis",
                "window",
                "arm",
                "dosed",
                "reached_end",
                "people",
                "events",
                "serious_people",
                "fatal_people",
                "people_lower",
                "people_upper",
                "person_days_to_first_or_end",
                "per_100k_dosed",
                "per_100k_person_years",
                "rate_ratio",
                "rate_ratio_low",
                "rate_ratio_high",
            ]
        )
        for name, brand in list(FILES.items())[:2]:
            d = read(name)
            scopes = [
                ("First dose " + label, d["windows"][key])
                for key, label in WINDOWS.items()
            ]
            scopes.extend(
                (
                    "Review wording · " + label,
                    d["sensitivity"]["wording"]["windows"][key],
                )
                for key, label in WINDOWS.items()
            )
            scopes.extend(
                [
                    ("Either dose days 0-27", d["either_dose_0_27"]),
                    ("After unblinding", d["post_unblinding"]),
                    ("Through release", d["through_release"]),
                ]
            )
            for i, arm in enumerate(ARMS):
                start = [d["trial"], brand, "Assigned"]
                for label, row in scopes:
                    days = row.get("person_days", [None, None])[i]
                    n = d["n"][i]
                    cnt = row["people"][i]
                    vals = (
                        [100000 * cnt / n, 36525000 * cnt / days]
                        if days
                        else [None, None]
                    )
                    rr = (
                        rate_ratio(row["people"], row["person_days"])
                        if days and min(row["people"]) > 0
                        else [None] * 3
                    )
                    w.writerow(
                        [
                            *start,
                            label,
                            arm,
                            n,
                            (row.get("through") or [None, None])[i],
                            cnt,
                            row["events"][i],
                            row["serious"][i],
                            row["fatal"][i],
                            None,
                            None,
                            days,
                            *vals,
                            *rr,
                        ]
                    )
                for dose in ["1", "2"]:
                    for k, label in LAST.items():
                        row = d["by_dose"][dose][k]
                        w.writerow(
                            [
                                *start,
                                "Last dose " + dose + " · " + label,
                                arm,
                                d["n" if dose == "1" else "second_doses"][i],
                                None,
                                row["people"][i],
                                row["events"][i],
                                row["serious"][i],
                                row["fatal"][i],
                                *([None] * 8),
                            ]
                        )
        a = read("az_mi")
        for i, arm in enumerate(ARMS):
            start = [a["trial"], "AstraZeneca", "Received"]
            w.writerow(
                [
                    *start,
                    "Unresolved registry period · serious only",
                    arm,
                    a["n"][i],
                    None,
                    None,
                    a["events"][i],
                    None,
                    None,
                    *a["people_bounds"][i],
                    *([None] * 6),
                ]
            )
            for term in a["terms"]:
                w.writerow(
                    [
                        *start,
                        "Registry serious only · " + term["term"],
                        arm,
                        a["n"][i],
                        None,
                        term["people"][i],
                        term["events"][i],
                        term["people"][i],
                        term["deaths"][i],
                        None,
                        None,
                        None,
                        term["per_100k"][i],
                        *([None] * 4),
                    ]
                )
