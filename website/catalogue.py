"""Generate the evidence index offline from the public review's structured sources.

The frozen identifier crosswalk in catalogue-data.json records only publication
metadata. It joins publisher links, DOI, PMID and PMC copies of one publication.
A supplementary table attached to a paper is indexed under that paper. A new
paper from the same trial, a preprint, or a correction keeps its own identity.
No source directory, downloads, participant files or operator stores are scanned.
"""

import hashlib
import ipaddress
import json
import re
from pathlib import Path
from urllib.parse import unquote, urldefrag, urlsplit

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "research" / "data"

# Explicit inputs keep new files, working copies and local data out of the build.
SOURCES = {
    "vaccine-audit": "dossiers:az micro moderna pfizer registry",
    "real-world-outcomes": "outcomes:effectiveness index ons pcr safety severe",
    "covid-mortality": "fatality:age certificates conditions denmark germany hospital",
    "covid-vaccine-comparison": "comparison:early korea named review",
    "day-zero-mortality": "dayzero:az daily germany revisions trials weekly",
    "mortality-77-101": "older:external literature provenance",
    "dcci-mortality": "dcci:analysis definition diagnoses insured reference",
    "dcci-follow-up": "dcci:followup",
    "ioannidis-and-raoult": "authors:austria breakthrough ifr ihu ioannidis marseille",
    "causes-of-death": "causes:cardiac dates neuro sudden tables thailand",
    "timing-and-ade": "ade:cases context immunity organs persistence timing",
    "public-statements": "claims:benchmarks east europe frde ukau usmedia west",
    "flu": "respiratory:covid gulf observations seasons",
    "mortality": "dayzero:daily trials weekly az",
}

# These sources supply numbers checked in the statement review. Other
# citations keep their existing status, including assessments in other reports.
FAUCI_ASSESSED = {
    "ensemble", "ky", "chi", "mn", "vsafe", "preprint",
    "rates", "eyre", "qatar", "recovery", "moderna",
}

# The flu chapters also document relevant cohorts excluded from pooling.
METHODS = [
    ("FLU.md", "https://doi.org/10.1093/cid/ciad660", True),
    ("FLU_GULF.md", "https://pubmed.ncbi.nlm.nih.gov/33893483/", False),
    ("FLU_GULF.md", "https://pubmed.ncbi.nlm.nih.gov/33761710/", False),
    ("FLU_GULF.md", "https://pubmed.ncbi.nlm.nih.gov/35135491/", False),
    ("FLU_GULF.md", "https://bmjpublichealth.bmj.com/content/1/1/e000479", False),
    ("FLU_SEASONS.md", "https://pmc.ncbi.nlm.nih.gov/articles/PMC9693626/", False),
    ("FLU_SEASONS.md", "https://academic.oup.com/jid/article/219/3/347/5054657", False),
]
# These two FDA listings are public documentation PDFs, with no row data.
PUBLIC_GUIDES = {
    "https://fdahhs.ent.box.com/s/3psctdrfhsuz9cmyzufi57z78faps9d9/file/2204342435932",
    "https://fdahhs.ent.box.com/s/3psctdrfhsuz9cmyzufi57z78faps9d9/file/2204342433532",
}
# Link to a descriptive landing page instead of any subject-level download.
SKIP = {
    "fdahhs.ent.box.com",
    "media.githubusercontent.com",
    "pdata0916.s3.us-east-2.amazonaws.com",
    "mdata0612.s3.us-east-2.amazonaws.com",
}


def _clean(url):
    if not isinstance(url, str) or not url.startswith("https://"):
        return ""
    link = urldefrag(url.strip()).url
    s = urlsplit(link)
    if not s.hostname or "." not in s.hostname or s.username or s.password or s.port:
        return ""
    if s.hostname.endswith(
        (
            ".local",
            ".internal",
            ".localhost",
            ".lan",
            ".onion",
            ".home",
            ".invalid",
            ".test",
        )
    ):
        return ""
    try:
        ipaddress.ip_address(s.hostname)
    except ValueError:
        pass
    else:
        return ""
    if (s.hostname in SKIP and link not in PUBLIC_GUIDES) or (
        s.hostname == "drelef.org" and not s.path.endswith("index.html")
    ):
        return ""
    if re.search(
        r"(?i)[?&](?:token|access_token|key|signature|x-amz-signature|password|api_key)=",
        link,
    ):
        return ""
    if re.search(r"[\s<>\\]", link) or len(link) > 1024:
        return ""
    return link


def _read(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf-8"))


def _traverse(obj):
    if isinstance(obj, dict):
        yield obj
        for item in obj.values():
            if isinstance(item, (dict, list)):
                yield from _traverse(item)
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                yield from _traverse(item)


def _identifiers(url):
    host = urlsplit(url).hostname
    path = unquote(urlsplit(url).path)
    if host == "pubmed.ncbi.nlm.nih.gov":
        return path.strip("/")
    if host in ("pmc.ncbi.nlm.nih.gov", "pmc-oa-opendata.s3.amazonaws.com") and (
        m := re.search(r"/(PMC\d+)", path)
    ):
        return m[1]
    if host == "cdn.ncbi.nlm.nih.gov" and (
        m := re.search("/pmc/blobs/[^/]+/([0-9]+)/", path)
    ):
        return "PMC" + m[1]
    if host == "www.nature.com" and "/articles/" in path:
        return "10.1038/" + path.split("/articles/")[1].removesuffix(".pdf")
    if host == "doi.org":
        # The PLOS workbook has its own supplemental DOI.
        return re.sub(
            r"^(10\.1371/journal\.[^.]+\.\d+)\.s\d+$", r"\1", path.strip("/").lower()
        )
    if host == "clinicaltrials.gov" and (m := re.search("/(NCT[0-9]{8})$", path)):
        return m[1]
    if m := re.search(r"10\.\d{4,9}/[a-z0-9._-]+", unquote(url), re.IGNORECASE):
        return re.sub(r"(?:v\d+\.full(?:\.pdf)?|\.pdf)$", "", m[0].lower())
    return ""


def _kind(url, ident, title, source_type):
    if ident.startswith("NCT") or "clinicaltrialsregister.eu/" in url:
        return "Trial registry"
    if "cdn.clinicaltrials.gov/" in url:
        return "Trial document"
    if ident.startswith("10.1101/"):
        return "Preprint"
    if ident.startswith(("10.5061/dryad.", "10.57760/sciencedb.")):
        return "Dataset"
    if ident.startswith("10."):
        if title in {
            "Department of Error.",
            "Errors in Results From Erroneous Exclusion of Participants in Analysis.",
        }:
            return "Journal notice"
        if re.match(
            r"^(?:correction|corrigendum|erratum|retraction|expression of concern|author correction)\b",
            title,
            re.IGNORECASE,
        ):
            return "Journal notice"
        return "Paper"
    if source_type:
        return source_type
    if re.search(
        r"\.(?:xlsx?|csv|zip|ods)(?:$|\?)|//(?:osf.io|github.com)/|raw-data-|/datasets/|//www.nzip.cz/data/\d+",
        url,
        re.IGNORECASE,
    ):
        return "Dataset"
    return "Official document"


class Library:
    def __init__(self):
        frozen = json.loads((HERE / "catalogue-data.json").read_text(encoding="utf-8"))
        self.metadata = {}
        for work in frozen["works"]:
            for key in ("pmid", "pmcid", "doi"):
                if val := work[key]:
                    if val in self.metadata:
                        raise ValueError("Ambiguous bibliographic record: " + val)
                    self.metadata[val] = work
        self.links = frozen["publisherLinks"]
        # The article, its Table 3 and the full PDF are one Minnesota study.
        eid = "https://wwwnc.cdc.gov/eid/article/30/7/"
        for page in ("23-1522-t3", "23-1522_article"):
            self.links[eid + page] = self.links[eid + "pdfs/23-1522-combined.pdf"]
        self.entries = {}

    def add(
        self,
        url,
        title="",
        report="",
        assessed=False,
        date="",
        source_type="",
        doi="",
        aliases=(),
    ):
        url = _clean(url)
        if not url:
            return
        key = doi.lower() if doi else self.links.get(url) or _identifiers(url)
        bib = self.metadata.get(key, {})
        doi = bib.get("doi") or (key if key.startswith("10.") else "")
        pmid = bib.get("pmid") or (key if key.isdigit() else "")
        pmcid = bib.get("pmcid") or (key if key.startswith("PMC") else "")
        trial = key if key.startswith("NCT") else ""
        canonical = url
        if trial:
            canonical = "https://clinicaltrials.gov/study/" + trial
        elif doi:
            canonical = "https://doi.org/" + doi
        elif pmid:
            canonical = "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/"
        elif pmcid:
            canonical = "https://pmc.ncbi.nlm.nih.gov/articles/" + pmcid + "/"
        elif key:
            raise ValueError("Unknown source identifier: " + key)
        if not title and not bib:
            return
        title = " ".join((bib.get("title") or title).split())
        date = str(date or "")
        year = bib.get("pubYear") or (
            date[:4] if re.match("^(?:19|20)[0-9]{2}", date) else ""
        )
        kind = _kind(url, doi or trial, title, source_type)
        if trial and not title.startswith(trial):
            title = trial + " · " + title
        if kind == "Trial document" and (m := re.search("NCT[0-9]{8}", url)):
            title = m[0] + " · " + title
        group = canonical.rstrip("/")
        if group not in self.entries:
            self.entries[group] = {
                "id": "doc-" + hashlib.sha256(group.encode()).hexdigest()[:20],
                "title": title,
                "year": year,
                "kind": kind,
                # A preprint DOI can redirect to a later version. Keep the
                # dated PDF used in the analysis as the direct reading link.
                "url": url if source_type == "Preprint" else canonical,
                "doi": doi,
                "pmid": pmid,
                "pmcid": pmcid,
                "trial": trial,
                "reports": [],
                "aliases": [],
                "stage": "Cited",
            }
        entry = self.entries[group]
        if report and report not in entry["reports"]:
            entry["reports"].append(report)
        if assessed:
            if entry["stage"] == "Cited":
                entry.update(title=title, kind=kind)
            entry["stage"] = "Assessed"
        if year and not entry["year"]:
            entry["year"] = year
        for alias in (url, *aliases):
            cleaned = _clean(alias)
            # A locator may cite a page of a multi-item issue whose PMC ID
            # belongs to another paper. It must not be a duplicate key.
            alt = _identifiers(cleaned) if cleaned else ""
            if alt and alt not in {doi, pmid, pmcid, trial}:
                continue
            if cleaned and cleaned != entry["url"] and cleaned not in entry["aliases"]:
                entry["aliases"].append(cleaned)

    def report(self, report, folder, stem):
        doc = _read(folder + "/" + stem)
        sources = list(_traverse(doc))
        refs = {
            item["id"]
            for row in sources
            for item in row.get("refs", [])
            if isinstance(item, dict) and "id" in item
        }
        refs.update(s for row in sources for s in row.get("sourceIds", []))
        for row in sources:
            if folder == "claims":
                if "who" in row:
                    self.add(
                        row["source"],
                        row["who"]
                        + " · "
                        + row["topic"]
                        + " · "
                        + row["country"]
                        + " · "
                        + str(urlsplit(row["source"]).hostname).removeprefix("www."),
                        report,
                        False,
                        row["date"],
                        "Public statement",
                    )
                    for link in ("evidence", "more", "updateUrl"):
                        self.add(row.get(link), report=report)
                elif "source" in row:
                    self.add(row["source"], row.get("title", ""), report)
                continue
            if "links" in row and folder == "dcci":
                for key, name in [
                    ("source", "Czech population overview"),
                    ("methods", "Czech population overview · Methods"),
                    ("insurance", "Czech health insurance reporting specification"),
                ]:
                    self.add(row["links"].get(key), name, report)
            if not row.get("url"):
                continue
            label = row.get("title") or row.get("label", "")
            issuer = row.get("issuer", "")
            if (
                issuer
                and label
                and issuer not in label
                and not label.startswith("NCT")
                and len(issuer) < 52
            ):
                label = issuer + " · " + label
            if folder == "dcci" and stem == "diagnoses" and not label:
                label = "NZIP · Chronic conditions data dictionary"
            if row["url"] == "https://drelef.org/ihu/index.html":
                continue
            assessed = (
                row.get("id") in refs
                or folder == "respiratory"
                or "csvSHA256" in row
                or (folder, stem)
                in {
                    ("dayzero", "trials"),
                    ("outcomes", "ons"),
                    ("authors", "ifr"),
                    ("authors", "austria"),
                    ("authors", "breakthrough"),
                    ("causes", "tables"),
                    ("older", "external"),
                }
            )
            aliases = []
            if folder == "respiratory":
                aliases.append(row.get("dataUrl"))
            if folder == "authors" and row.get("article"):
                aliases.append(row["article"])
            self.add(
                row["url"],
                label,
                report,
                assessed,
                row.get("date"),
                doi=row.get("doi", ""),
                aliases=aliases,
            )


def catalogue():
    """Return one publication or primary document per entry with report backlinks."""
    library = Library()
    for report, spec in SOURCES.items():
        folder, stems = spec.split(":")
        for stem in stems.split():
            library.report(report, folder, stem)
    for md, url, assessed in METHODS:
        if url not in (DATA.parent / "docs" / md).read_text(encoding="utf-8"):
            raise ValueError(f"{url} no longer cited in {md}")
        library.add(url, report="flu", assessed=assessed)
    bench = _read("benchmarks")
    releases = _read("releases")
    for item in bench["documents"]:
        library.add(
            item["url"],
            item["title"],
            assessed=True,
            date=item["published_on"],
            doi=item.get("doi", ""),
            aliases=[releases[item["id"]]["url"]],
        )
    for study in bench["studies"]:
        if nct := study["registry_id"]:
            library.add(
                "https://clinicaltrials.gov/study/" + nct,
                study["name"] + " · " + study["intervention"],
            )
    for filename in ["announcements", "concerns", "early-reports", "statements"]:
        for row in _read(filename):
            library.add(row["url"], row["title"], date=row["date"])
    for key, source in _read("trial-integrity/sources").items():
        library.add(source["url"], source["title"], report="trial-data",
                    assessed=key not in {"az-request", "az-share"})
    for brand in ("pfizer", "moderna", "az"):
        for doc in _read(f"trial-integrity/{brand}_day0")["sources"]:
            library.add(doc["url"], doc["title"], report="trial-day-zero", assessed=True)
    for item in ("moderna_assessments", "assessment_reasons", "pfizer_assessments", "az_assessments"):
        for doc in _read(f"trial-integrity/{item}")["sources"]:
            library.add(doc["url"], doc["title"], report="missing-assessments", assessed=True)
    for item in ("moderna_ir45", "ir45_correspondence", "pfizer_ir45", "az_ir45"):
        for doc in _read(f"trial-integrity/{item}")["sources"]:
            library.add(doc["url"], doc["title"], report="request-45", assessed=True)
    for item in ("mi_followup", "moderna_mi_followup", "pfizer_mi_followup"):
        for doc in _read(f"trial-integrity/{item}")["sources"]:
            library.add(doc["url"], doc["title"], report="mi-followup", assessed=True)
    for item in ("pfizer_mi", "pfizer_mi_cases", "moderna_mi", "az_mi"):
        for doc in _read(f"trial-integrity/{item}")["sources"]:
            library.add(doc["url"], doc["title"], report="heart-attacks", assessed=True)
    for item in ("pfizer_events", "pfizer_safety_tables", "pfizer_youth_safety"):
        for doc in _read(f"trial-integrity/{item}")["sources"]:
            library.add(doc["url"], doc["title"], report="pfizer-events", assessed=True)
    for item in ("pfizer_diaries", "pfizer_derivation", "moderna_diaries", "az_diaries"):
        for doc in _read(f"trial-integrity/{item}")["sources"]:
            library.add(doc["url"], doc["title"], report="diary-audit", assessed=True)
    for source in _read("synthetic/sources"):
        library.add(source["url"], source.get("article", source["title"]), report="synthetic",
                    assessed=source["group"] != "Clinical", doi=source.get("doi",""),
                    source_type="Dataset" if source["group"] != "Clinical" else "Paper")
        if "paper" in source:
            library.add(source["paper"], source["title"] + " · Paper", report="synthetic",
                        assessed=source["id"] == "misc", source_type="Paper")
    library.add("https://github.com/dnncha/pubbug/blob/2a920174cba985c53de864f0df99a054b84fbd58/data/workbook-observations.json",
                "PubBug · Workbook observations", report="synthetic", source_type="Method")
    for key, source in _read("fauci/sources").items():
        library.add(
            source["url"],
            source["title"],
            report="fauci",
            assessed=key in FAUCI_ASSESSED,
            date=source["year"],
            source_type=source["kind"],
        )
    return sorted(
        library.entries.values(),
        key=lambda row: (-int(row["year"] or 0), row["title"].casefold(), row["id"]),
    )
