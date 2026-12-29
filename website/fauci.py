"""Source-linked statement review. All public charts and filters run locally."""
from collections import Counter
import csv
from datetime import date
from html import escape as h
import json
from pathlib import Path
from urllib.parse import urlparse

import fauci_deaths

ROOT = Path(__file__).resolve().parents[1] / "research/data/fauci"
CASES = json.loads((ROOT / "checks.json").read_text())
SOURCES = json.loads((ROOT / "sources.json").read_text())
LABELS = {
    "Contradicted": "A literal claim conflicts with a specific record or calculation.",
    "Overstated": "The wording went beyond the evidence available at the time.",
    "Needs context": "A distinction changes what a reasonable reader could infer.",
    "Unresolved": "The evidence cannot settle the precise question.",
    "Revised": "The public advice subsequently changed.",
    "Qualified": "The claim holds within its stated scope.",
}
TITLE = "Anthony Fauci · COVID-19 statements"


def external(key, long=False):
    s = SOURCES[key]
    u = urlparse(s["url"])
    if u.scheme != "https" or not u.hostname or u.username:
        raise ValueError("Check citation " + key)
    detail = f'<small>{h(s["where"])}</small>' if long else ""
    return f'<a href="{h(s["url"])}" target="_blank" rel="noopener noreferrer">{h(s["title"])} ↗{detail}</a>'


def compare(title, caption, rows, unit="%", maximum=100):
    def bar(label, value, note):
        if not 0 <= value <= maximum:
            raise ValueError(label)
        return f"""<div class="af-row"><span>{h(label)}</span>
<svg aria-hidden="true" viewBox="0 0 1000 12" preserveAspectRatio="none"><rect width="1000" height="12" rx="6" fill="#dfe9eb"/>
<rect width="{1000*value/maximum:.2f}" height="12" rx="6"/></svg>
<b>{value:.1f}{unit}</b><small>{h(note)}</small></div>"""

    return f"""<figure class="af-plot"><h3>{h(title)}</h3>
{''.join(bar(*row) for row in rows)}<figcaption>{h(caption)}</figcaption></figure>"""


def metrics(title, *items):
    return f"""<figure class="af-metrics"><h3>{h(title)}</h3><div>
{''.join(f'<p><b>{h(str(a))}</b>{h(b)}</p>' for a,b in items)}</div></figure>"""


def efficacy(a, va, b, vb):
    return 100 * (1 - (a / va) / (b / vb))


def graphic(key):
    if key == "trial":
        return compare("J&J efficacy against severe or critical COVID-19",
            "The bars use the published trial estimates. Each bar lists vaccine and placebo cases and their respective person-years, followed by the 95% confidence interval. The two onset windows overlap.",
            [("From day 14",73.1,"8 / 380.2 vs 30 / 382.9 person-years · 40.0–89.4%"),
             ("From day 28",81.7,"4 / 377.0 vs 22 / 379.0 person-years · 46.2–95.4%")]) + f"""
<details class="af-calc"><summary>Recalculate from Table 3</summary><p>Efficacy = 100 × (1 − vaccine incidence ÷ placebo incidence).</p>
<p>Day 28 and later · 100 × [1 − (4 ÷ 377) ÷ (22 ÷ 379)] = <b>{efficacy(4,377,22,379):.2f}%</b>.</p>
<p>Day 14 and later · 100 × [1 − (8 ÷ 380.2) ÷ (30 ÷ 382.9)] = <b>{efficacy(8,380.2,30,382.9):.2f}%</b>. Rounded person-time can shift the last digit.</p></details>"""
    if key == "symptoms":
        return compare("Same eight symptomatic cases, different questions",
            "The first two bars divide by detected breakthroughs. The third divides by everyone classified as vaccinated in the Kentucky analysis.",
            [("Chicago",800/22,"8 of 22 possible breakthroughs with symptoms"),
             ("Kentucky",800/22,"8 of 22 breakthroughs with symptoms"),
             ("Kentucky",800/127,"8 of 127 vaccinated people with symptomatic infection")])
    if key == "deaths":
        return fauci_deaths.render()
    if key == "transmission":
        return compare("PCR positivity in exposed contacts",
            "Each bar expresses the adjusted rate in contacts of a two-dose index case relative to an unvaccinated index case at 100%. These are relative rates. They do not give absolute probabilities. Ranges give 95% confidence intervals.",
            [("Pfizer · Alpha",32,"Rate ratio 0.32 · 0.21–0.48"),
             ("Pfizer · Delta",50,"Rate ratio 0.50 · 0.39–0.65"),
             ("AstraZeneca · Alpha",48,"Rate ratio 0.48 · 0.30–0.78"),
             ("AstraZeneca · Delta",76,"Rate ratio 0.76 · 0.70–0.82")])
    if key == "boosters":
        crude = (3473/4018929)/(313/3351598)
        return metrics("Confirmed infection · three ways to compare the groups",
            (f"{crude:.2f}×","Crude rate ratio from Table 2"),("11.4×","Adjusted ratio, two doses vs day 12 onward"),("4.7×","Adjusted ratio, days 4–6 vs day 12 onward")) + """
<details class="af-calc"><summary>Check the units and days at risk</summary>
<p>3,473 ÷ 4,018,929 person-days compared with 313 ÷ 3,351,598 person-days gives the crude ratio. After adjustment the estimate was 11.4 (95% CI 10.0–12.9).</p>
<p>100 × (1 − 1 ÷ 11.4) = 91.2% lower incidence. The uncounted interval in the main estimate runs from the booster date through day 11.</p></details>"""
    if key == "safety":
        return compare("Day-one reports after the first dose",
            "Each percentage is the share of respondents reporting that symptom for that product. The same person can appear in both symptom groups.",
            [("Pfizer",21.9,"Fatigue"),("Moderna",25.1,"Fatigue"),("Pfizer",17.5,"Headache"),("Moderna",19.9,"Headache")])
    if key == "children":
        n = 3031 + 1761
        return metrics("What a zero count can miss",("0","Myocarditis cases observed"),(f"{n:,}","Children receiving Moderna"),(f"{100000*(1-.05**(1/n)):.1f}","Illustrative upper limit per 100,000")) + """
<details class="af-calc"><summary>Why an upper limit?</summary><p>For zero cases in 4,792 independent observations with equal risk and complete ascertainment, the exact one-sided 95% binomial upper limit is 1 − 0.05^(1/4,792). This illustration assumes a common observation window. It is neither an observed rate nor a lifetime limit.</p></details>"""
    if key == "certificates":
        return metrics("Minnesota · two definitions of a COVID death",
            ("13,591","State review · 13,108 + 483"),("13,521","Death certificates · 13,108 + 413"),("896","Disagreements · 483 + 413")) + """
<p class="af-note">The net difference was 70 deaths, or 0.52% of the state count. Looking only at the two totals hides which records changed.</p>"""
    return ""


def card(c, n):
    key, label = c["id"], c["verdict"]
    primary = SOURCES[c["refs"][0]]
    fmt = date.fromisoformat(c["date"]).strftime("%d %b %Y").lstrip("0")
    label_id = list(LABELS).index(label)
    sources = "".join(f"<li>{external(k,True)}</li>" for k in c["refs"])
    return f"""<details class="af-check" id="{key}" data-verdict="{h(label)}" data-topic="{h(c["topic"])}"{" open" if n==1 else ""}>
<summary><span class="af-no">{n:02}</span><span class="af-question">
<span class="af-line"><span>{fmt} · {h(c["topic"])}</span><span class="af-tag af-t{label_id}">{h(label)}</span></span>
<strong>{h(c["title"])}</strong><span class="af-short">{h(c["summary"])}</span></span><span class="af-plus" aria-hidden="true"></span></summary>
<div class="af-body">
<blockquote>“{h(c["quote"])}”<cite>{external(c['refs'][0])} · {h(primary["where"])}</cite></blockquote>
{graphic(key)}
<h3>At the time</h3><p>{h(c["then"])}</p>
<h3>Evidence check</h3><p>{h(c["check"])}</p>
<h3>What this establishes</h3><p>{h(c["limits"])}</p>
<details class="af-refs"><summary>Sources &amp; locations · {len(c["refs"])}</summary><ol>{sources}</ol></details>
<a class="af-link" href="#{key}">Link to this check ↗</a></div></details>"""


def search_entries():
    return [dict(section="fauci",id=c["id"],title=c["title"],meta="Anthony Fauci · "+c["verdict"],
                 keywords=" ".join([c["topic"],c["quote"],c["summary"],c["date"]])) for c in CASES]


def export(folder):
    fauci_deaths.export(folder)
    with (folder/"checks.csv").open("w",encoding="utf-8-sig",newline="") as out:
        w=csv.writer(out)
        keys="id date topic verdict title quote summary then check limits".split()
        w.writerow([*keys,"source_urls","locators"])
        for c in CASES:
            w.writerow([*(c[k] for k in keys),*(" | ".join(SOURCES[r][k] for r in c["refs"]) for k in ("url","where"))])


def page(count):
    totals=Counter(c["verdict"] for c in CASES)
    groups=sorted(set(c["topic"] for c in CASES))
    parts="".join(f'<button type="button" class="af-t{i}" data-label="{label}" aria-pressed="false">{label} <b>{totals[label]}</b></button>' for i,label in enumerate(LABELS))
    definitions="".join(f"<p><b>{label}</b> · {h(note)}</p>" for label,note in LABELS.items())
    return f"""<article class="wrap af">
<div class="af-head"><div class="af-top"><a href="../statements/">← Statements</a><span>Evidence review · 29 Dec 2026</span></div>
<h1>Anthony Fauci on COVID-19</h1>
<p>What he said, what the evidence showed then, and where the record changed.</p></div>
<div class="af-feature">
<a href="#trial"><span>01 · J&amp;J trial</span><strong>81.7%</strong>Severe disease efficacy from day 28 in South Africa, described as virtually 100% <b>↘</b></a>
<a href="#deaths"><span>04 · Mortality</span><strong>99.2%</strong>His estimate for the unvaccinated share of June COVID deaths. Can we reproduce it? <b>↘</b></a>
<a href="#boosters"><span>07 · Booster timing</span><strong>Days 0–11</strong>The days excluded from the headline comparison in Israel <b>↘</b></a>
</div>
<div class="af-links"><a href="../papers/?report=fauci#library">Browse {count} sources ↗</a>
<a href="checks.csv" download>Checks &amp; sources ↓ CSV</a><button type="button" id="af-print">Print / save PDF</button>
<a href="../papers/?report=fauci#submit">Suggest a paper ↗</a></div>
<section class="af-criteria"><details><summary>How to read these findings</summary>
<p>These {len(CASES)} selected checks examine wording, numbers and the timing of evidence. They include two topics from the original 82-statement register. A check can cover several appearances. Counts describe this selection only. They cannot establish intent, fraud or how often a speaker was wrong.</p>
<p>The first reference identifies the statement. Short excerpts use the wording of the linked transcripts or reporting, with typographic punctuation normalized. Dates refer to the broadcast or publication. We distinguish later evidence from information then available. This independent AI-assisted review has not undergone external peer review.</p>
{definitions}</details></section>
<div class="af-tools" hidden><div class="af-top"><h2>Explore the record</h2><span id="af-count" role="status"></span></div>
<div class="af-input"><input id="af-search" type="search" aria-label="Search checks" placeholder="Search quotes, evidence or sources">
<select id="af-topic" aria-label="Topic"><option value="">All topics</option>{''.join(f'<option>{k}</option>' for k in groups)}</select>
<select id="af-sort" aria-label="Order"><option value="editorial">Featured first</option><option value="old">Earliest first</option><option value="new">Latest first</option></select>
<button id="af-reset" type="button">Reset</button></div><div class="af-options"><button type="button" data-label="" aria-pressed="true">All {len(CASES)}</button>{parts}</div></div>
<div id="af-list">{"".join(card(c,i) for i,c in enumerate(CASES,1))}</div>
<p class="af-none" hidden>No matches. Try another word or clear your filters.</p>
</article>"""
