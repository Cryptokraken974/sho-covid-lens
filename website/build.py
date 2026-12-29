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
EDITION = "28 Dec 2026"
ASSETS = (
    "mark.svg",
    "main.css",
    "main.js",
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
    "review/": "Public review",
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
<header><div class="wrap bar">{brand()}<nav aria-label="Main">{links}</nav><div class="top-tools flex">{navigation(BASE)}{button(BASE + "challenge/", "Challenge a finding", "primary", icon("link"))}</div></div></header>
<main id="main">{content}</main>
<footer><div class="wrap"><div class="bar">{brand()}<div class="footlinks"><a href="{BASE}method/">Method &amp; limits</a><a href="{BASE}review/#track">Track a challenge</a><a href="{BASE}method/#privacy">Privacy</a><a href="{BASE}notices.txt">Credits</a>{external(GIT, "Source code")}</div></div>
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


def home():
    pills = "".join(
        f'<button type="button" aria-pressed="false" data-select="category" data-option="{h(v)}">{h(v)}<span>{sum(1 for r in reports if r["category"] == v)}</span></button>'
        for v in ("Trials", "Mortality", "Safety", "Public statements")
    )
    headline = f"""<section class="wrap overview">
<div class="headrow flex between"><div><h1>COVID-19 evidence</h1>
<p>{len(reports)} reports <i>·</i> {sum(map(len, views.values())) + len(mortality.charts())} charts <i>·</i> {len(records)} statement checks</p></div>
<div class="edition">{icon("date")} Evidence snapshot <b>{EDITION}</b></div></div>
{mortality.shortcuts(BASE)}<div class="focus-grid">{revision(DATA.parent, BASE)}{verdicts(records, BASE)}</div></section>"""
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
<div class="flex index-actions"><a href="{BASE}method/#ratings">Assessment guide</a>
<a href="{BASE}reports/public-statements/">Report {icon("link")}</a><a href="{BASE}statements.csv" download>{icon("download")} CSV</a></div></div>
<div class="explore-claims">
<section class="viz summary-viz"><div class="flex between"><h2>Assessment</h2><span class="count-note">Full sample</span></div><p class="read-guide">Each segment counts statements with the same assessment.</p>{ring(records, BASE, False)}</section>
{group_bars(records)}</div>
<div class="filter-tray"><div class="flex between"><h2>Statement index</h2><span class="live-total" aria-live="polite"></span></div>
{filters(records, [("country", "All locations"), ("topic", "All topics"), ("kind", "All roles"), ("verdict", "All assessments")], "statements")}</div>
<div class="rows">{"".join(map(claim_card, records))}</div>
<a class="to-top" href="#main">Back to charts ↑</a></div>"""
    sheet("statements/", "Public statements", summary, content, "statements/")


def reviews(finding=""):
    return f"""<section class="reviews" id="reviews"><h2>Public challenges</h2>
<div id="public" data-finding="{finding}" aria-live="polite">Loading challenges…</div>
<noscript>Enable JavaScript to load the public discussion.</noscript></section>"""


def challenge_tools(r):
    return f"""<div class="quick-tools">
{button(BASE + "challenge/?finding=" + r["id"], "Challenge this finding", "primary", icon("arrow"))}
<div class="flex between"><a href="#reviews">Public review ↓</a>
<button type="button" data-copy>Copy link</button></div></div>"""


def detail(r, is_report):
    group = "reports" if is_report else "statements"
    path = f"{group}/{r['id']}/"
    trail = pager(r, reports if is_report else records, BASE, group)
    aside = challenge_tools(r)
    if is_report:
        title = r["title"]
        description = r["summary"]
        copy = f"""<div class="headrow flex between"><div><span class="subject {color(r)}">{icon(r["category"])}{h(r["category"])}</span><h1>{h(title)}</h1></div>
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
{aside}</section></aside></div>"""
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
        f'<article class="wrap detail-page">{trail}{copy}{reviews(r["id"])}</article>'
    )
    sheet(path, title, description, content, "#reports" if is_report else "statements/")


def editorial():
    sheet(
        "method/",
        "Method and limits",
        "How COVID Lens evaluates statements, handles uncertainty and responds to public corrections.",
        f"""
<div class="wrap prose"><div class="eyebrow">Research notes · {EDITION}</div><h1>How to read this project</h1>
<p class="lead">We compare what a source actually said with what its data can support. Every assessment is open to challenge.</p>
<ol class="steps"><li>{icon("Method")}Source</li><li>{icon("chart")}Calculation</li><li>{icon("Statements")}Assessment</li><li>{icon("Public review")}Review</li></ol><h2>How we reviewed the evidence</h2>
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
<p>Reviewers check the source, timing, endpoint and proposed correction. A challenge can be published for discussion, the finding can stand or be corrected, or the question can remain unresolved. The reviewer should cite the reason for the decision. Changes to reports and data belong in the repository’s revision history. <a href="{BASE}review/">See public responses →</a></p>
<h2 id="privacy">Privacy and submissions</h2>
<p>No sign-in or contact details are required. The review form sends your text and evidence link to this site's moderation queue. Use public research only. Omit personal details, patient records, confidential data and links that grant access to restricted documents. Share only material you can make public.</p>
<p>Moderators can remove sensitive material or decline inappropriate submissions. Declining a submission removes its text and source from the queue. Approved material is published with the reviewer's response. A receipt lets you look up the status and response. Keep it safe. The queue retains pending entries for review and keeps status and decision records.</p>
<p>The form uses a keyed identifier derived from the network address for rate limits. Entries expire after a day and are cleared on later submissions. The host may keep standard access logs. We use no advertising or analytics. Following external links takes you to sites with their own policies.</p>
</div>""",
        "method/",
    )

    sheet(
        "review/",
        "Public review",
        "See published challenges, read decisions and check a submission by its receipt.",
        f"""
<div class="wrap prose"><div class="eyebrow">Evidence and corrections</div><h1>Public review</h1>
<ol class="steps"><li>{icon("link")}Cite evidence</li><li>{icon("search")}Review</li><li>{icon("check")}Publish decision</li></ol><p>Submissions stay in moderation until approved.</p>
<div class="actions">{button(BASE + "challenge/", "Challenge a finding")}<a href="#track">Track a submission ↓</a></div>
{reviews()}
<section class="block" id="track"><h2>Track a submission</h2>
<p>Use the 32-character receipt from your submission. Only the status and reviewer response are available here.</p>
<form id="lookup"><label for="receipt">Receipt</label><div class="actions"><input id="receipt" name="id" maxlength="32" pattern="[a-f0-9]{{32}}" required autocomplete="off" spellcheck="false"><button class="btn primary">Check status</button></div></form><div role="status" id="status"></div>
</section></div>""",
        "review/",
    )
    opts = "".join(
        f'<option value="{r["id"]}">{h(r["title"])}</option>' for r in reports
    )
    claims = "".join(
        f'<option value="{r["id"]}">{h(r["who"])} · {fmt(r)} · {h(r["topic"])} ({r["id"]})</option>'
        for r in sorted(records, key=lambda r: r["who"])
    )
    sheet(
        "challenge/",
        "Challenge a finding",
        "Submit a public source, describe a specific discrepancy and propose a correction.",
        f"""
<div class="wrap prose"><div class="eyebrow">Public review</div><h1>Challenge a finding</h1>
<p class="lead">One public source. A specific correction. No account needed.</p>
<noscript>Enable JavaScript to send a challenge or {external(GIT + "/issues/new/choose", "use GitHub")}.</noscript>
<section id="confirmation" class="block" tabindex="-1" hidden><h2>Submission received</h2><p id="receiptHelp"></p>
<label for="code">Save this receipt</label><div class="actions"><input id="code" readonly><button type="button" class="btn outline" data-copy="code">Copy receipt</button></div>
<div class="actions"><a id="follow" href="{BASE}review/#track">Check status →</a><a href="{BASE}">Back to reports</a></div></section>
<form id="submit" class="submission" method="post" autocomplete="off">
<label for="finding">Which finding?</label>
<select id="finding" name="finding" required><option value="">Choose a report or statement</option><optgroup label="Reports">{opts}</optgroup><optgroup label="Statements">{claims}</optgroup></select>
<a id="selected" target="_blank" rel="noopener" hidden>Open selected finding ↗</a>
<label for="type">What needs review?</label>
<select name="type" id="type" required><option value="">Choose a reason</option><option value="source">Source, quotation or translation</option><option value="data">Data or calculation</option><option value="method">Method or study design</option><option value="interpretation">Interpretation or missing context</option><option value="other">Other evidence</option></select>
<label for="evidence">Public evidence link</label><p>Use an HTTPS link to a paper, registry, dataset or other verifiable source.</p>
<input name="evidence" id="evidence" type="url" required pattern="https://.+" placeholder="https://doi.org/…" maxlength="2048">
<label for="argument">Where is the discrepancy?</label><p>Identify the passage, page or table. Explain how your source changes the analysis. Use 20 to 3,000 characters.</p>
<textarea id="argument" name="argument" required minlength="20" maxlength="3000" rows="6"></textarea>
<label for="correction">What should change?</label><p>Give the revised wording, calculation or conclusion. Use 10 to 1,500 characters.</p>
<textarea name="correction" id="correction" required minlength="10" maxlength="1500" rows="4"></textarea>
<div hidden><label>Leave blank<input type="text" name="website" tabindex="-1" autocomplete="off"></label></div>
<label class="consent"><input required type="checkbox"><span>My submission contains no personal or confidential data. I agree to publication of this text and link after moderation.</span></label>
<p>No account required. Save your receipt to check the response. <a href="{BASE}method/#privacy">Privacy and moderation</a></p>
<p id="error" role="alert"></p>
<button type="submit" class="btn primary" disabled>Submit for review {arrow}</button></form></div>""",
        "review/",
    )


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
    (OUT / "findings.json").write_text(json.dumps(ids))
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
    copy(HERE / "api" / "challenges.php", OUT / "challenges.php")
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
    mortality.export(DATA.parent, OUT)
    sheet(
        "mortality/",
        "All-cause mortality from day 0",
        "Compare all-cause mortality with exact-day, prior-infection and placebo trial data.",
        mortality.explorer(BASE, GIT, version),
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
        ),
        "#reports",
    )
    sheet(
        "flu/emergency/",
        "COVID-19 vs seasonal flu in emergency care",
        "Compare intensive care admission and 30-day mortality among emergency patients by age.",
        mortality.influenza(BASE, GIT),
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
        toolbar = f"""<div class="cvl-links"><a href="{BASE}reports/{r["id"]}/">← Visual summary</a><a href="{BASE}#reports">All reports</a><a href="{BASE}challenge/?finding={r["id"]}">Challenge this report ↗</a></div>"""
        transformed = page.replace("<title>", guard + "<title>", 1).replace(
            "<body>", "<body>" + toolbar, 1
        )
        built[0].unlink()
        (OUT / "read" / (r["id"] + ".html")).write_text(transformed)
        detail(r, True)
    for r in records:
        detail(r, False)
    home()
    statements()
    editorial()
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
        f"Built {len(urls)} pages and {len(reports)} dashboards for {len(ids)} reviewable records"
    )


if __name__ == "__main__":
    build()
