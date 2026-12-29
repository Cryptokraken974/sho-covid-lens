"""Assemble the public site from explicit, versioned inputs."""

import base64
import hashlib
import json
import re
import shutil
import subprocess
from datetime import date
from html import escape as h
from pathlib import Path
from urllib.parse import urlparse

from catalogue import catalogue
import papers
import fauci
import synthetic
import trial_data
import trial_day_zero
import assessments
import diaries
import events
import heart
import followup
import ir45
import mortality
import respiratory
from visuals import (
    chart_panel,
    get_views,
    group_bars,
    icon,
    mini,
    navigation,
    pager,
    related_topic,
    revision,
    ring,
    supporting,
    verdicts,
)

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent / "research"
OUT = HERE.parent / "dist" / "covid19"
BASE = "/covid19/"
ORIGIN = "https://djsho.eu"
GIT = "https://github.com/Cryptokraken974/sho-covid-lens"
EDITION = "29 Dec 2026"
ASSETS = (
    "mark.svg",
    "main.css",
    "main.js",
    "trial-data.css",
    "trial-data.js",
    "trial-day-zero.css",
    "trial-day-zero.js",
    "assessments.css",
    "assessments.js",
    "diaries.css",
    "diaries.js",
    "events.js",
    "events.css",
    "heart.css",
    "followup.css",
    "ir45.css",
    "synthetic.css",
    "synthetic.js",
    "fauci.js",
    "fauci.css",
    "fauci-deaths.css",
    "papers.js",
    "papers.css",
    "explore.css",
    "explore.js",
    "mortality.js",
    "mortality.css",
    "respiratory.css",
    "respiratory.js",
)
DATA = RESEARCH / "data" / "claims"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


reports = load(HERE / "reports.json")
records = [
    r
    for f in ("west", "east", "ukau", "frde", "europe", "usmedia")
    for r in load(DATA / (f + ".json"))
]
start = [
    "au-skerritt-infection",
    "us-biden-infection",
    "fr-veran-symptoms",
    "uk-ons-third",
    "jp-nhk-bereaved",
    "kr-yonhap-breakthrough",
    "de-lauterbach-safety",
    "us-pfizer-severe",
]
records.sort(
    key=lambda r: (
        start.index(r["id"]) if r["id"] in start else len(start),
        r["date"],
        r["id"],
    )
)
bench = {b["id"]: b for b in load(DATA / "benchmarks.json")}
labels = {
    "Contradicted": "A counterexample or a direct numerical mismatch conflicts with the statement as worded.",
    "Overstated": "The claim goes beyond the population, outcome or certainty supported by the evidence.",
    "Revised": "A later correction or update materially changed the account.",
    "Unresolved": "The evidence or wording leaves the question open.",
    "Qualified": "The statement fits the evidence within the stated scope or acknowledges the relevant uncertainty.",
}
flags = [
    "",
    "outcomes",
    "fatality",
    "comparison",
    "dayzero",
    "older",
    "dcci",
    "followup",
    "authors",
    "causes",
    "ade",
    "claims",
]
modes = dict(
    zip(
        (
            "vaccine-audit",
            "real-world-outcomes",
            "covid-mortality",
            "covid-vaccine-comparison",
            "day-zero-mortality",
            "mortality-77-101",
            "dcci-mortality",
            "dcci-follow-up",
            "ioannidis-and-raoult",
            "causes-of-death",
            "timing-and-ade",
            "public-statements",
        ),
        flags,
        strict=True,
    )
)
views = get_views(DATA.parent, records, ORIGIN + BASE)
nav = {
    "": "Overview",
    "#reports": "Reports",
    "statements/": "Statements",
    "papers/": "Papers",
    "method/": "Method",
}
arrow = '<span class="arr" aria-hidden="true">→</span>'
up = '<span class="up" aria-hidden="true">↗</span>'
version = hashlib.sha256(
    b"".join((HERE / "static" / a).read_bytes() for a in ASSETS)
    + b"".join(
        (DATA.parent / "respiratory" / f"{name}.json").read_bytes()
        for name in respiratory.SOURCES
    )
).hexdigest()[:10]


def fmt(r):
    return date.fromisoformat(r["date"]).strftime("%d %b %Y").lstrip("0")


def external(url, label):
    parts = urlparse(url)
    if parts.scheme != "https" or not parts.hostname or parts.username:
        raise ValueError("Check external citation")
    return f'<a target="_blank" rel="noopener noreferrer" href="{h(url)}">{h(label)} {up}</a>'


def brand():
    return f'<a class="brand" href="{BASE}"><img width="35" height="35" src="{BASE}mark.svg" alt="">COVID Lens</a>'


def button(target, text, style="primary", icon=arrow):
    return f'<a href="{h(target)}" class="btn {style}">{h(text)} {icon}</a>'


def sheet(path, title, description, content, active=""):
    canonical = ORIGIN + BASE + path
    name = h(title) + " · COVID Lens"
    descriptor = h(description)
    links = "".join(
        f'<a href="{BASE}{key}" '
        + ('aria-current="page"' if key == active else "")
        + f">{icon(label)}<span>{label}</span></a>"
        for key, label in nav.items()
    )
    flu_css = (
        f'<link rel="stylesheet" href="{BASE}respiratory.css?v={version}">'
        if path.startswith("flu/")
        else ""
    )
    if path in ("pfizer-events/", "heart-attacks/", "mi-followup/", "request-45/"):
        flu_css += f'<link rel="stylesheet" href="{BASE}trial-day-zero.css?v={version}"><link rel="stylesheet" href="{BASE}assessments.css?v={version}"><link rel="stylesheet" href="{BASE}events.css?v={version}"><script defer src="{BASE}events.js?v={version}"></script>'
    if path == "request-45/":
        flu_css += f'<link rel="stylesheet" href="{BASE}ir45.css?v={version}">'
    if path == "mi-followup/":
        flu_css += f'<link rel="stylesheet" href="{BASE}followup.css?v={version}">'
    if path == "heart-attacks/":
        flu_css += f'<link rel="stylesheet" href="{BASE}heart.css?v={version}">'
    if path == "diary-audit/":
        flu_css += f'<link rel="stylesheet" href="{BASE}trial-day-zero.css?v={version}"><link rel="stylesheet" href="{BASE}assessments.css?v={version}"><link rel="stylesheet" href="{BASE}diaries.css?v={version}"><script defer src="{BASE}diaries.js?v={version}"></script>'
    if path == "missing-assessments/":
        flu_css += f'<link rel="stylesheet" href="{BASE}trial-day-zero.css?v={version}"><link rel="stylesheet" href="{BASE}assessments.css?v={version}"><script defer src="{BASE}assessments.js?v={version}"></script>'
    if path == "trial-day-zero/":
        flu_css += f'<link rel="stylesheet" href="{BASE}trial-day-zero.css?v={version}"><script defer src="{BASE}trial-day-zero.js?v={version}"></script>'
    if path == "trial-data/":
        flu_css += f'<link rel="stylesheet" href="{BASE}synthetic.css?v={version}"><link rel="stylesheet" href="{BASE}trial-data.css?v={version}"><script defer src="{BASE}trial-data.js?v={version}"></script>'
    if path == "synthetic/":
        flu_css += f'<link rel="stylesheet" href="{BASE}synthetic.css?v={version}"><script defer src="{BASE}synthetic.js?v={version}"></script>'
    if path == "fauci/":
        flu_css += f'<link rel="stylesheet" href="{BASE}fauci.css?v={version}"><link rel="stylesheet" href="{BASE}fauci-deaths.css?v={version}"><script defer src="{BASE}fauci.js?v={version}"></script>'
    if path == "papers/":
        flu_css += f'<link rel="stylesheet" href="{BASE}papers.css?v={version}"><script defer src="{BASE}papers.js?v={version}"></script>'
    file = OUT / path / "index.html"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(
        f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}</title><meta name="description" content="{descriptor}"><meta name="color-scheme" content="light">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'">
<link rel="canonical" href="{canonical}"><meta property="og:url" content="{canonical}">
<meta property="og:title" content="{name}"><meta property="og:description" content="{descriptor}">
<meta property="og:type" content="article"><meta property="og:site_name" content="COVID Lens">
<link rel="icon" href="{BASE}mark.svg"><link rel="stylesheet" href="{BASE}main.css?v={version}">
<link rel="stylesheet" href="{BASE}explore.css?v={version}">
<link rel="stylesheet" href="{BASE}mortality.css?v={version}">
{flu_css}<script defer src="{BASE}main.js?v={version}"></script><script defer src="{BASE}explore.js?v={version}"></script></head><body>
<a class="skip" href="#main">Skip to content</a>
<header><div class="wrap bar">{brand()}<nav aria-label="Main">{links}</nav><div class="top-tools flex">{navigation(BASE)}{button(BASE + "papers/#submit", "Submit a paper", "primary", icon("link"))}</div></div></header>
<main id="main">{content}</main>
<footer><div class="wrap"><div class="bar">{brand()}<div class="footlinks"><a href="{BASE}method/">Method &amp; limits</a><a href="{BASE}papers/">Papers &amp; studies</a><a href="{BASE}method/#privacy">Privacy</a><a href="{BASE}notices.txt">Credits</a>{external(GIT, "Source code")}</div></div>
<p>An independent, AI-assisted review of selected COVID-19 evidence. For research and public scrutiny. No individual medical advice.</p></div></footer>
</body></html>""",
        encoding="utf-8",
    )


def badge(verdict):
    return f'<span class="badge {h(verdict)}">{h(verdict)}</span>'


def filters(items, fields, noun):
    def select(k, name):
        opts = "".join(
            f"<option>{h(v)}</option>" for v in sorted({i[k] for i in items})
        )
        return f'<select aria-label="{name}" name="{k}"><option value="">{name}</option>{opts}</select>'

    placeholder = "Search reports" if noun == "reports" else "Name, quote or keyword"
    return f"""<form id="filters" class="filters" role="search">
<label class="search"><svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="10" cy="10" r="7"/><path d="m15 15 7 7"/></svg>
<input type="search" name="q" aria-label="{placeholder}" placeholder="{"Search" if noun == "reports" else placeholder}"></label>
{"".join(select(k, v) for k, v in fields)}
<button class="reset" type="reset">Reset</button></form>
<p id="count" class="muted" aria-live="polite" data-noun="{noun}" hidden></p>"""


def attrs(r, keys):
    return " ".join(f'data-{k}="{h(r[k])}"' for k in keys)


def report_card(i, r):
    series = views[r["id"]]
    v = series[0]
    tiny = v["kind"] == "interval"
    return f"""<a class="report result {color(r)}" href="{BASE}reports/{r["id"]}/" {attrs(r, ["category"])} data-search="{h(r["question"] + " " + r["summary"] + " " + " ".join(c["tab"] + " " + c["title"] for c in series))}">
<div class="flex between"><span class="subject">{icon(r["category"])}{h(r["category"])}</span>{icon("link")}</div>
<h3>{h(r["title"])}</h3>
<div class="card-chart">{mini(v)}
<div><strong>{h(v["title"])}</strong><small>{h(v["tab"])}{" · 95% intervals" if tiny else (" · " + h(" / ".join(v["legend"])) if "legend" in v else "")}</small></div></div>
<div class="card-bottom"><span>{icon("chart")}{len(series)} charts</span><span>{r["pages"]} pages</span><span>Open {icon("arrow")}</span></div></a>"""


def color(r):
    return {
        "Trials": "aqua",
        "Mortality": "indigo",
        "Safety": "amber",
        "Public statements": "pink",
    }[r["category"]]


def spotlight():
    return f'<a class="focus-fauci" href="{BASE}fauci/"><span>In depth</span><strong>Anthony Fauci on COVID-19</strong><small>{len(fauci.CASES)} checks · Trials, mortality &amp; public policy</small>{icon("arrow")}</a>'


def home():
    pills = "".join(
        f'<button type="button" aria-pressed="false" data-select="category" data-option="{h(v)}">{h(v)}<span>{sum(1 for r in reports if r["category"] == v)}</span></button>'
        for v in ("Trials", "Mortality", "Safety", "Public statements")
    )
    headline = f"""<section class="wrap overview">
<div class="headrow flex between"><div><h1>COVID-19 evidence</h1>
<p>{len(reports)} reports <i>·</i> {sum(map(len, views.values())) + len(mortality.charts())} charts <i>·</i> {len(records)} statement checks
<a class="source-jump" href="{BASE}papers/#library">{icon("Papers")} Browse all sources {icon("arrow")}</a></p></div>
<div class="edition">{icon("date")} Evidence snapshot <b>{EDITION}</b></div></div>
<div class="focus-audits"><a class="focus-assessments focus-ir" href="{BASE}request-45/"><strong>FDA request 45 · The 29 missing rows</strong><span>Reconstruct Moderna’s reply and compare Pfizer and AstraZeneca</span>{icon("arrow")}</a><a class="focus-assessments" href="{BASE}mi-followup/"><strong>13 heart attacks in detail</strong><span>Moderna dose 2 · Crossover · FDA request 45</span>{icon("arrow")}</a><a class="focus-assessments" href="{BASE}heart-attacks/"><strong>Heart attacks from day 0</strong><span>Follow two cases and compare three trials</span>{icon("arrow")}</a><a class="focus-assessments" href="{BASE}pfizer-events/"><strong>Pfizer’s 84 adverse events</strong><span>From missing diaries to official safety reports</span>{icon("arrow")}</a><a class="focus-assessments" href="{BASE}missing-assessments/"><strong>Missed assessments and deaths</strong><span>Trace Moderna’s 8 vs 1 and compare other trials</span>{icon("arrow")}</a></div><div class="featured-reviews"><a class="focus-fauci focus-day" href="{BASE}trial-day-zero/"><span>Day 0 · Trial comparisons</span><strong>Vaccine trials from day 0</strong><small>Exclusions · Safety · Efficacy</small>{icon("arrow")}</a><a class="focus-fauci focus-trials" href="{BASE}trial-data/"><span>Clinical records</span><strong>Vaccine trial data audit</strong><small>Pfizer · Moderna · AstraZeneca</small>{icon("arrow")}</a><a class="focus-fauci focus-synthetic" href="{BASE}synthetic/"><span>Data integrity</span><strong>Synthetic data checks</strong><small>{len(synthetic.SOURCES)} files · Inspect the albumin finding</small>{icon("arrow")}</a>{spotlight()}</div>{mortality.shortcuts(BASE)}<div class="focus-grid">{revision(DATA.parent, BASE)}{verdicts(records, BASE)}</div></section>"""
    content = f"""{headline}<section id="reports" class="wrap library">
<div class="lib-head"><h2>Research library</h2>
<div class="topic-tabs" role="group" aria-label="Report topics"><button type="button" data-select="category" data-option="" aria-pressed="true">All <span>{len(reports)}</span></button>{pills}</div>
{filters(reports, [("category", "All topics")], "reports")}
</div>
<div class="grid">{"".join(report_card(i, r) for i, r in enumerate(reports, 1))}</div>
</section>"""
    sheet(
        "",
        "COVID-19 evidence dashboard",
        "Interactive charts, original sources and open review for 12 COVID-19 reports and 82 public statements.",
        content,
    )


def claim_card(r):
    keys = ["country", "topic", "verdict", "kind"]
    excerpt = ("“" + r["quote"] + "”") if r["quote"] else r["claim"]
    return f"""<a class="result statement" {attrs(r, keys)} data-search="{h(" ".join([r["role"], r["kind"], r["claim"], r["why"], r["id"], r["then"], r["later"]]))}" href="{BASE}statements/{r["id"]}/">
<div class="who"><b>{h(r["who"])}</b><small>{h(r["country"])} · {fmt(r)}</small></div>
<div class="ex"><small>{h(r["topic"])}</small><span dir="auto">{h(excerpt)}</span></div>{badge(r["verdict"])}{icon("next")}</a>"""


def statements():
    summary = "Compare 82 statements from 11 countries and European Union institutions."
    content = f"""<div class="wrap library index">
<div class="headrow flex between"><div><h1>Public statements</h1><p>Selected statements · 11 countries + EU institutions</p></div>
<div class="flex index-actions"><a href="{BASE}papers/?report=public-statements#library">{icon("Papers")} Sources</a>
<a href="{BASE}method/#ratings">Assessment guide</a>
<a href="{BASE}reports/public-statements/">Report {icon("link")}</a><a href="{BASE}statements.csv" download>{icon("download")} CSV</a></div></div>
{spotlight()}<div class="explore-claims">
<section class="viz summary-viz"><div class="flex between"><h2>Assessment</h2><span class="count-note">Full sample</span></div><p class="read-guide">Each segment counts statements with the same assessment.</p>{ring(records, BASE, False)}</section>
{group_bars(records)}</div>
<div class="filter-tray"><div class="flex between"><h2>Statement index</h2><span class="live-total" aria-live="polite"></span></div>
{filters(records, [("country", "All locations"), ("topic", "All topics"), ("kind", "All roles"), ("verdict", "All assessments")], "statements")}</div>
<div class="rows">{"".join(map(claim_card, records))}</div>
<a class="to-top" href="#main">Back to charts ↑</a></div>"""
    sheet("statements/", "Public statements", summary, content, "statements/")


def paper_tools(report_id):
    return f"""<div class="quick-tools">
{button(BASE + "papers/?report=" + report_id + "#submit", "Submit a paper", "primary", icon("arrow"))}
<div class="flex between"><a href="{BASE}papers/?report={report_id}#library">Report sources →</a>
<button type="button" data-copy>Copy link</button></div></div>"""


def source_panel(report_id, documents, explorer=False):
    """Keep the citations in the published snapshot readable without JS or the API."""
    def filter_select(key, label, default):
        values = sorted({p[key] for p in documents})
        if len(values) < 2:
            return ""
        options = "".join(f"<option>{h(v)}</option>" for v in values)
        return f'<select name="{key}" aria-label="{label}"><option value="">{default}</option>{options}</select>'

    def citation(p):
        identifiers = [
            "DOI " + p["doi"] if p["doi"] else "",
            "PMID " + p["pmid"] if p["pmid"] else "",
            p["pmcid"], p["trial"],
        ]
        reference = " · ".join(filter(None, identifiers)) or urlparse(p["url"]).hostname.removeprefix("www.")
        info = " · ".join(filter(None, [p["year"], p["kind"], reference]))
        return f"""<li data-kind="{h(p["kind"])}" data-stage="{h(p["stage"])}" data-aliases="{h(" ".join(p["aliases"]))}">
<a href="{h(p["url"])}" target="_blank" rel="noopener noreferrer">
<span><small>{h(info)}</small> <b dir="auto">{h(p["title"])}</b></span>
<span class="source-stage">{h(p["stage"])}</span>{icon("link")}</a></li>"""

    title = "Explorer sources" if explorer else "Report sources"
    return f"""<section class="viz source-panel{" wrap" if explorer else ""}" id="sources" aria-labelledby="sources-title" tabindex="-1">
<div class="flex between"><h2 id="sources-title">{title} <span>{len(documents)}</span></h2>
<a id="sources-library" href="{BASE}papers/?report={report_id}#library">Open in library {icon("arrow")}</a></div>
<form id="source-filters" role="search" aria-label="Search {title.lower()}" hidden>
<label class="search">{icon("search")}<input type="search" name="q" placeholder="Search title, year or identifier" aria-label="Search title, year or identifier"></label>
{filter_select("kind", "Document type", "All types")}{filter_select("stage", "Assessment", "All statuses")}
<button type="reset" class="reset" hidden>Clear</button></form>
<ul id="source-list">{"".join(citation(p) for p in documents)}</ul>
<div class="flex between" id="source-controls" hidden><span class="muted" role="status" id="source-count"></span>
<button type="button" class="reset" id="source-more"></button></div></section>"""


def detail(r, is_report, documents=()):
    group = "reports" if is_report else "statements"
    path = f"{group}/{r['id']}/"
    trail = pager(r, reports if is_report else records, BASE, group)
    aside = paper_tools(r["id"] if is_report else "public-statements")
    if is_report:
        title = r["title"]
        description = r["summary"]
        copy = f"""<div class="headrow flex between"><div><div class="flex source-kicker"><span class="subject {color(r)}">{icon(r["category"])}{h(r["category"])}</span>
<a class="source-jump" href="#sources">{icon("Papers")} {len(documents)} sources ↓</a></div><h1>{h(title)}</h1></div>
<div class="flex doc-actions">{button(BASE + "read/" + r["id"] + ".html", "Full analysis", "primary", icon("link"))}
{button(BASE + "pdf/" + r["file"], f"PDF · {r['pages']} pages", "outline", icon("link"))}</div></div>
{mortality.shortcuts(BASE) if r["category"] == "Mortality" else ""}
<div class="pagegrid"><div>
{chart_panel(views[r["id"]], r["id"])}
<noscript><p>Enable JavaScript to interact with the charts or open the PDF above.</p></noscript>
</div>
<aside><section class="viz report-switcher"><div class="flag">Report guide</div>
<p class="question">{h(r["question"])}</p>
<details><summary>About this report</summary><p>{h(description)}</p></details>
{"<a class='all-checks' href='" + BASE + "statements/'>Browse all 82 checks →</a>" if r["id"] == "public-statements" else ""}
<label for="jump">Jump to report</label><select id="jump" data-route="reports">{"".join(f'''<option value="{s['id']}" {"selected" if r == s else ""}>{i:02} · {h(s["title"])}</option>''' for i, s in enumerate(reports, 1))}</select>
{aside}</section></aside></div>
{source_panel(r["id"], documents)}"""
    else:
        title = r["who"] + " · " + r["topic"]
        description = r["claim"]
        b = bench[r["comparison"]]
        quote = (
            f'<blockquote dir="auto">“{h(r["quote"])}”</blockquote>'
            if r["quote"]
            else '<p class="muted">Source summary</p>'
        )
        later = (
            f'<section class="follow-up"><h3>Follow-up on record</h3><p>{h(r["update"])}</p>{external(r["updateUrl"], "Read the follow-up")}</section>'
            if r.get("update")
            else ""
        )
        extra = external(r["more"], "Additional evidence") if r.get("more") else ""
        copy = f"""<div class="headrow flex between"><div><div class="flag">{h(r["country"])} · {fmt(r)} · {h(r["topic"])}</div>
<h1>{h(r["who"])}</h1><p>{h(r["role"])}</p></div>{badge(r["verdict"])}</div>
<div class="pagegrid single-record"><section class="viz evidence">
{quote}<p>{h(description)}</p><p class="source">{external(r["source"], "Source record")} <span>{h(r["where"])}</span></p>
<div class="judgement tone-{r["verdict"]}">{badge(r["verdict"])}<strong>{h(r["why"])}</strong></div>
<div class="sequence"><section><h3>At the time</h3><p>{h(r["then"])}</p></section>
<section><h3>Later evidence</h3><p>{h(r["later"])}</p></section>{later}</div>
<div class="flex cites">{external(r["evidence"], "Check the evidence")}{extra}
<a href="{BASE}method/#ratings">Assessment guide {icon("arrow")}</a></div></section>
<aside>{supporting(b, BASE)}<div class="viz">{aside}</div></aside></div>{related_topic(records, r, BASE)}"""
    content = (
        f'<article class="wrap detail-page">{trail}{spotlight() if r["id"]=="public-statements" or r.get("who")=="Anthony Fauci" else ""}{copy}</article>'
    )
    sheet(path, title, description, content, "#reports" if is_report else "statements/")


def editorial():
    sheet(
        "method/",
        "Method and limits",
        "How COVID Lens evaluates statements, handles uncertainty and reviews new evidence.",
        f"""
<div class="wrap prose"><div class="eyebrow">Research notes · {EDITION}</div><h1>How to read this project</h1>
<p class="lead">We compare what a source actually said with what its data can support. Suggest a study if we missed relevant evidence.</p>
<ol class="steps"><li>{icon("Method")}Source</li><li>{icon("chart")}Calculation</li><li>{icon("Statements")}Assessment</li><li>{icon("Papers")}Review</li></ol><h2>How we reviewed the evidence</h2>
<p>This is an independent, AI-assisted collection of selected investigations. AI helped identify passages, translate material, write software and draft interpretations. Automated tests check the software. Independent expert review of the full collection is still pending.</p>
<p>The reports describe their study designs, sources, endpoints and limitations. We distinguish published estimates from calculations we made from available data. Different time windows and populations can give different answers. An association on its own cannot establish causation.</p>
<p>Our statement checks prioritize widely reported assurances, numerical claims, changes and corrections. We also include qualified statements and challenges to vaccine safety. This sample cannot be used to rank speakers or countries. We assess wording and evidence. We make no finding about intent, fraud or liability.</p>
<details class="graph-help"><summary>How to read the charts</summary>
<p>Bars start at zero. Dots show estimates and horizontal lines show 95% intervals. The dashed marker shows no difference when the measure has a reference value. On a log scale, equal distances represent equal ratios.</p>
<p>Select a row or a point to check its details. The table shows all rows. Download the CSV for the underlying values, scope and source of that view.</p></details>
<h2 id="ratings">Reading the assessments</h2>
<p>Each check identifies its date, the record we relied on, what was known at the time and later evidence. Quotation marks identify short original-language excerpts. Other text is our summary. Some original recordings were unavailable and we relied on contemporary reporting. Some publishers restrict access.</p>
{"".join('<div class="definition">' + badge(k) + "<p>" + v + "</p></div>" for k, v in labels.items())}
<h2>Verification and corrections</h2>
<p>Review the <a href="{BASE}statements.csv" download>statement table</a>, <a href="{BASE}sources.csv" download>citation list</a> and <a href="{BASE}benchmarks.csv" download>comparison notes</a>. Source files, methods and tests are on {external(GIT, "GitHub")}. The public code includes aggregated results. Repeating some analyses from scratch requires access to the original source datasets.</p>
<p>Suggest new evidence in the <a href="{BASE}papers/">papers library</a>. A reviewer checks submissions manually. The website cannot start a research job. Each scientific change needs a separate review and publication step.</p>
<h2 id="privacy">Privacy and submissions</h2>
<p>Use a public study identifier or citation link. Leave out personal details, patient records, confidential data and private access links. No account is needed to submit. We store the citation and optional note in a private inbox. An approved citation can appear in the library after assessment. Your note stays private.</p>
<p>The site checks duplicate references and limits submissions using a keyed identifier derived from the connection address. Rate records older than a day are cleared on later attempts. Hosting logs are separate. We use no advertising or analytics. Public bibliographic identifiers may be sent to research databases to obtain the study. Source links open external sites with their own policies.</p>
</div>""",
        "method/",
    )
    sheet("papers/", "Papers and studies", "Search the evidence library or suggest a paper for analysis.",papers.page(),"papers/")


def copy(src, dst):
    if not src.is_file() or src.is_symlink():
        raise ValueError(f"Expected regular file {src.name}")
    shutil.copyfile(src, dst)


def build():
    if OUT.is_symlink() or OUT.parent.is_symlink():
        raise ValueError("Invalid output path")
    if OUT.is_dir():
        shutil.rmtree(OUT)
    (OUT / "read").mkdir(parents=True)
    (OUT / "pdf").mkdir()
    ids = [r["id"] for r in reports + records]
    assert len(set(ids)) == len(ids) and all(
        re.fullmatch(r"[a-z0-9-]+", i) for i in ids
    )
    assert set(modes) == {r["id"] for r in reports}
    assert {r["verdict"] for r in records} == set(labels)
    index = {r["id"]:r["title"] for r in reports}
    index["trial-data"]=trial_data.TITLE
    index["diary-audit"]=diaries.TITLE
    index["pfizer-events"]=events.TITLE
    index["request-45"]=ir45.TITLE
    index["mi-followup"]=followup.TITLE
    index["heart-attacks"]=heart.TITLE
    index["missing-assessments"]=assessments.TITLE
    index["trial-day-zero"]=trial_day_zero.TITLE
    index.update(synthetic=synthetic.TITLE,fauci=fauci.TITLE,flu="COVID-19 vs seasonal flu",mortality="All-cause mortality explorer")
    entries=catalogue()
    if not entries or any(set(p["reports"])-set(index) for p in entries):
        raise ValueError("Check catalogue report links")
    (OUT/"catalogue.json").write_text(json.dumps({"papers":entries,"reports":index},ensure_ascii=False))
    (OUT / "titles.json").write_text(
        json.dumps(
            {
                r["id"]: {
                    "title": r["title"]
                    if "title" in r
                    else f"{r['who']} · {r['topic']} · {fmt(r)}",
                    "section": "reports" if "title" in r else "statements",
                }
                for r in reports + records
            },
            ensure_ascii=False,
        )
    )
    for f in ASSETS:
        copy(HERE / "static" / f, OUT / f)
    copy(HERE / "api" / "papers.php", OUT / "papers.php")
    licenses = []
    modules = RESEARCH / "node_modules"
    for fam, style in (
        ("newsreader", "normal"),
        ("newsreader", "italic"),
        ("inter", "normal"),
    ):
        font = modules / "@fontsource-variable" / fam
        copy(
            font / "files" / f"{fam}-latin-wght-{style}.woff2",
            OUT / f"{fam}-{style}.woff2",
        )
        if style == "normal":
            licenses.append((font / "LICENSE").read_text())
    for name in ("react", "react-dom", "lucide-react"):
        licenses.append((modules / name / "LICENSE").read_text())
    (OUT / "notices.txt").write_text("\n\n".join(licenses))
    search_index = [
        {
            "section": "reports",
            "id": r["id"],
            "title": r["title"],
            "meta": r["category"],
            "keywords": r["summary"]
            + " "
            + " ".join(c["title"] + " " + c["tab"] for c in views[r["id"]]),
        }
        for r in reports
    ] + [
        {
            "section": "statements",
            "id": r["id"],
            "title": r["who"],
            "meta": r["topic"] + " · " + r["country"] + " · " + fmt(r),
            "keywords": " ".join([r["quote"], r["claim"], r["verdict"], r["role"]]),
        }
        for r in records
    ]
    search_index = [dict(section="explorer", id="trial-data", title=trial_data.TITLE,
                        meta="Clinical data integrity", keywords="Pfizer Moderna AstraZeneca vaccine trials random sequence synthetic lab measurements deaths adverse events efficacy missing files C4591001 P301 AZD1222"),
                    dict(section="explorer", id="request-45", title=ir45.TITLE,
                        meta="Regulatory audit · 29 missing records", keywords="infarction MI chest pain discomfort dose 2 IR45 IR 45 request 45 FDA 29 missing omitted records Pfizer AstraZeneca Moderna grades followup correction"),
                    dict(section="explorer", id="mi-followup", title=followup.TITLE,
                        meta="13 heart attacks · Moderna & Pfizer", keywords="infarction myocardial MI heart attack dose 2 IR 45 request placebo crossover Pfizer Moderna age sex comorbidities related FDA"),
                    dict(section="explorer", id="heart-attacks", title=heart.TITLE,
                        meta="Heart attacks · three trials", keywords="infarction myocardial MI heart attack day 0 timing fall hospitalization dose 2 NSTEMI 84 Pfizer Moderna AstraZeneca crossover SAE placebo"),
                    dict(section="explorer", id="pfizer-events", title=events.TITLE,
                        meta="Safety reports · Pfizer", keywords="84 events missing negative diary diaries 686 38 people age sex dose fatigue symptoms timing onset severity myocardium hospitalization Pfizer C4591001 FDA adverse events myocardial infarction"),
                    dict(section="explorer", id="diary-audit", title=diaries.TITLE,
                        meta="Pfizer diary data · 686 weeks", keywords="missed missing assessments diary diaries reactogenicity symptoms adverse event rates negative count hospital myocarditis Korea England FDA Pfizer Moderna AstraZeneca safety"),
                    dict(section="explorer", id="missing-assessments", title=assessments.TITLE,
                        meta="Moderna · 8 vs 1", keywords="missed missing assessments diary diaries swab timing 8 vs 1 deaths causes comorbidities Pfizer Moderna P301 AstraZeneca trial"),
                    dict(section="explorer", id="trial-day-zero", title=trial_day_zero.TITLE,
                        meta="Exclusions, unblinding and clinical outcomes", keywords="C4591001 P301 COVE D8110C00001 Pfizer Moderna AstraZeneca vaccine day 0 protocol deviations exclusions withdrawals adverse events death placebo timing censoring efficacy safety unblinding crossover"),
                    dict(section="explorer", id="synthetic", title=synthetic.TITLE,
                        meta="Numerical forensics", keywords="synthetic fabrication fabricated fraud generated random numbers PRNG Python NumPy PubBug spreadsheet albumin MIS-C seed 42 10.1371/journal.pone.0313843")] + fauci.search_entries() + search_index
    search_index += [
        {
            "section": "explorer",
            "id": "mortality",
            "title": "All-cause mortality from day 0",
            "meta": "Interactive comparison",
            "keywords": "death vaccinated unvaccinated trial placebo age sex comorbidity comorbidities DCCI prior infection dose period vaccine day zero Pfizer Moderna AstraZeneca",
        },
        {
            "section": "explorer",
            "id": "flu",
            "title": "COVID-19 vs seasonal flu",
            "meta": "Per 100,000 infections",
            "keywords": "severity severe death risk mortality intensive care ICU influenza Stockholm infection age sex hospital comorbidities Qatar Emirates UAE Netherlands seasonal flu",
        },
    ]
    by_report = {
        slug: [p for p in entries if slug in p["reports"]] for slug in index
    }
    if not all(by_report.values()):
        raise ValueError("A published report is missing its source list")
    mortality.export(DATA.parent, OUT)
    sheet(
        "mortality/",
        "All-cause mortality from day 0",
        "Compare all-cause mortality with exact-day, prior-infection and placebo trial data.",
        mortality.explorer(BASE, GIT, version)
        + source_panel("mortality", by_report["mortality"], explorer=True),
        "#reports",
    )
    respiratory_studies = respiratory.export(DATA.parent, OUT / "flu")
    sheet(
        "flu/",
        "COVID-19 vs seasonal flu",
        "Hospital admission, intensive care and deaths per 100,000 estimated infections by age, sex, medical risk and study period.",
        respiratory.comparison(
            BASE,
            GIT,
            version,
            mortality.explore_header(BASE, True),
            respiratory_studies,
        ) + source_panel("flu", by_report["flu"], explorer=True),
        "#reports",
    )
    sheet(
        "flu/emergency/",
        "COVID-19 vs seasonal flu in emergency care",
        "Compare intensive care admission and 30-day mortality among emergency patients by age.",
        mortality.influenza(BASE, GIT)
        + source_panel("flu", by_report["flu"], explorer=True),
        "#reports",
    )
    (OUT / "search.json").write_text(json.dumps(search_index, ensure_ascii=False))
    for r in reports:
        assert re.fullmatch(r"[a-z0-9-]+\.pdf", r["file"])
        copy(RESEARCH / "public" / "static" / r["file"], OUT / "pdf" / r["file"])
        args = [
            "node",
            "scripts/portable-vaccines.cjs",
            str(OUT / "read"),
            "--html-only",
        ]
        mode = modes[r["id"]]
        if mode:
            args.append("--" + mode)
        subprocess.run(args, cwd=RESEARCH, check=True)
        built = [i for i in (OUT / "read").glob("*.html") if i.name[0].isupper()]
        assert len(built) == 1
        page = built[0].read_text()
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        guard = f"""<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; font-src data:; img-src 'self' data: blob:; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer"><link rel="icon" href="{BASE}mark.svg">
<style>.cvl-links{{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 4%;background:#073e3b;font:540 14px/1.5 'Inter Variable',sans-serif;flex-wrap:wrap}}.cvl-links a{{color:#f6fff7}}.cvl-links a:last-child{{color:#dffc95}}@media print{{.cvl-links{{display:none}}}}</style>"""
        toolbar = f"""<div class="cvl-links"><a href="{BASE}reports/{r["id"]}/">← Visual summary</a><a href="{BASE}reports/{r["id"]}/#sources">Report sources</a><a href="{BASE}#reports">All reports</a><a href="{BASE}papers/?report={r["id"]}#submit">Submit a paper ↗</a></div>"""
        transformed = page.replace("<title>", guard + "<title>", 1).replace(
            "<body>", "<body>" + toolbar, 1
        )
        built[0].unlink()
        (OUT / "read" / (r["id"] + ".html")).write_text(transformed)
        detail(r, True, by_report[r["id"]])
    for r in records:
        detail(r, False)
    home()
    statements()
    editorial()
    sheet("fauci/", fauci.TITLE, "Compare 19 checks of Anthony Fauci’s pandemic statements with trial data, public records and later research.",
          fauci.page(len(by_report["fauci"])) + '<div class="wrap">' + source_panel("fauci",by_report["fauci"]) + '</div>', "statements/")
    fauci.export(OUT / "fauci")
    sheet("synthetic/", synthetic.TITLE, "Check COVID-19 data for random number sequences and follow an albumin finding through the published tables.",
          synthetic.page() + '<div class="wrap">' + source_panel("synthetic",by_report["synthetic"]) + '</div>')
    synthetic.export(OUT / "synthetic")
    sheet("trial-data/", trial_data.TITLE, "Explore Pfizer, Moderna and AstraZeneca trial disclosures, clinical outcomes, numerical checks and missing files.",
          trial_data.page() + '<div class="wrap">' + source_panel("trial-data",by_report["trial-data"]) + '</div>')
    trial_data.export(OUT / "trial-data")
    sheet("trial-day-zero/", trial_day_zero.TITLE, "Compare dated trial outcomes from the first dose, inspect eligibility rules and follow participants through unblinding.",
          trial_day_zero.page() + '<div class="wrap">' + source_panel("trial-day-zero",by_report["trial-day-zero"]) + '</div>')
    trial_day_zero.export(OUT / "trial-day-zero")
    sheet("missing-assessments/", assessments.TITLE, "Trace the nine deaths with missed assessments in Moderna’s trial and compare gaps in Pfizer and AstraZeneca.",
          assessments.page() + '<div class="wrap">' + source_panel("missing-assessments",by_report["missing-assessments"]) + '</div>')
    assessments.export(OUT / "missing-assessments")
    sheet("diary-audit/", diaries.TITLE, "Trace Pfizer’s 686 missing diary weeks, recalculate adverse event rates and compare hospital studies.",
          diaries.page() + '<div class="wrap">' + source_panel("diary-audit",by_report["diary-audit"]) + '</div>')
    diaries.export(OUT / "diary-audit")
    sheet("pfizer-events/", events.TITLE, "Follow 84 events into Pfizer’s safety reports. Compare symptoms, severity, onset, dose, age and sex.",
          events.page() + '<div class="wrap">' + source_panel("pfizer-events",by_report["pfizer-events"]) + '</div>')
    events.export(OUT / "pfizer-events")
    sheet("heart-attacks/", heart.TITLE, "Compare heart attacks by arm and dose in Pfizer, Moderna and AstraZeneca trials. Review two serious events after dose 2.",
          heart.page() + '<div class="wrap">' + source_panel("heart-attacks",by_report["heart-attacks"]) + '</div>')
    heart.export(OUT / "heart-attacks")
    sheet("mi-followup/", followup.TITLE, "Explore four Moderna heart attacks after dose 2 and nine after placebo crossover. Check timing, clinical histories and FDA request 45.",
          followup.page() + '<div class="wrap">' + source_panel("mi-followup",by_report["mi-followup"]) + '</div>')
    followup.export(OUT / "mi-followup")
    sheet("request-45/", ir45.TITLE, "Rebuild the response to FDA request 45, inspect 29 absent dose-two rows and review the evidence for a correction. Compare Pfizer and AstraZeneca.",
          ir45.page() + '<div class="wrap">' + source_panel("request-45",by_report["request-45"]) + '</div>')
    ir45.export(OUT / "request-45")
    subprocess.run(
        ["python3", "scripts/claims_archive.py", str(OUT.parent / "tables")],
        cwd=RESEARCH,
        check=True,
    )
    for f in ("Statements", "Benchmarks", "Sources"):
        copy(OUT.parent / "tables" / (f + ".csv"), OUT / (f.lower() + ".csv"))
    urls = [
        (p.parent.relative_to(OUT).as_posix() + "/") if p.parent != OUT else ""
        for p in sorted(OUT.rglob("index.html"))
    ]
    body = "".join(f"<url><loc>{ORIGIN}{BASE}{u}</loc></url>\n" for u in urls)
    (OUT / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}</urlset>'
    )
    print(
        f"Built {len(urls)} pages and {len(reports)} dashboards for {len(ids)} report and statement records"
    )


if __name__ == "__main__":
    build()
