"""Small PubMed E-utilities client. Keep PubMed's XML separate from PMC full text."""

import json
import re
from datetime import date
from urllib.parse import unquote, urlencode, urlsplit

from .extract import parse_xml, plain_text as _text
from .transport import fetch

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
PAGE_SIZE = 10
PMID = re.compile(r"[1-9][0-9]{0,8}")
PMCID = re.compile(r"PMC[1-9][0-9]{0,9}")
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def _url(service, **params):
    return BASE + service + ".fcgi?" + urlencode(dict(db="pubmed", tool="sho-covid-lens", **params))


def _term(query):
    """Recognize pasted citations. Never treat a supplied URL as a fetch destination."""
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 500:
        raise ValueError("Provide a PubMed query or identifier of up to 500 characters.")
    value = " ".join(query.split())
    if re.match(r"https?://", value, re.I):
        url = urlsplit(value)
        path = unquote(url.path.strip("/"))
        if url.hostname == "pubmed.ncbi.nlm.nih.gov":
            value = "PMID:" + path
        elif url.hostname in ("www.ncbi.nlm.nih.gov", "pmc.ncbi.nlm.nih.gov") and re.fullmatch(
            r"(?:pmc/)?articles/PMC[0-9]+", path, re.I
        ):
            value = "PMCID:" + path.split("/")[-1]
        elif url.hostname in ("doi.org", "dx.doi.org"):
            value = "DOI:" + path
        else:
            raise ValueError("Use a PubMed, PMC, or DOI link, or enter search terms.")
    if match := re.fullmatch(r"(?:PMID\s*:?\s*)?([1-9][0-9]{0,8})", value, re.I):
        return match[1] + "[PMID]", "id", match[1]
    if match := re.fullmatch(r"(?:PMCID\s*:?\s*(?:PMC)?|PMC)\s*([1-9][0-9]{0,9})", value, re.I):
        pmcid = "PMC" + match[1]
        return pmcid, "pmcid", pmcid
    if match := re.fullmatch(r'(?:DOI\s*:?\s*)?(10\.[0-9]{4,9}/[^"\s]+)', value, re.I):
        return f'"{match[1]}"[AID]', "doi", match[1]
    if re.match(r"^(?:PMID|PMCID|DOI)\s*:", value, re.I) or value.isdecimal():
        raise ValueError("Invalid PubMed, PMC, or DOI identifier.")
    return value, None, None


def _date(node):
    if node is None:
        return ""
    year = node.findtext("Year", "")
    if not re.fullmatch(r"[0-9]{4}", year):
        match = re.search(r"[0-9]{4}", node.findtext("MedlineDate", ""))
        return match[0] if match else ""
    month = node.findtext("Month", "").lower()[:3]
    if month in MONTHS:
        month = str(MONTHS.index(month) + 1)
    if not month.isdecimal() or not 1 <= int(month) <= 12:
        return year
    try:
        return date(int(year), int(month), int(node.findtext("Day", ""))).isoformat()
    except ValueError:
        return f"{year}-{int(month):02d}"


def _status(types, references):
    # Direction matters. A retraction notice is distinct from its subject.
    if "Retracted Publication" in types or "RetractionIn" in references:
        return "retracted"
    if (
        "Retraction Notice" in types
        or "Retraction of Publication" in types
        or "RetractionOf" in references
    ):
        return "retraction"
    if "Published Erratum" in types or "ErratumFor" in references:
        return "correction"
    if references & {"ErratumIn", "UpdateIn", "CorrectedandRepublishedIn"}:
        return "updated"
    return "indexed"


def _metadata(record):
    citation = record.find("MedlineCitation")
    if citation is None:
        return None  # The EFetch result can also contain book chapters.
    article = citation.find("Article")
    pmid = citation.findtext("PMID", "")
    if article is None or not PMID.fullmatch(pmid):
        raise ValueError("PubMed supplied incomplete citation metadata.")
    ids = {
        x.get("IdType"): _text(x) for x in record.findall("./PubmedData/ArticleIdList/ArticleId")
    }
    doi = ids.get("doi") or _text(article.find("ELocationID[@EIdType='doi']"))
    pmcid = ids.get("pmc", "").upper()
    published = _date(article.find("ArticleDate")) or _date(
        article.find("Journal/JournalIssue/PubDate")
    )
    authors = []
    for author in article.findall("AuthorList/Author"):
        name = _text(author.find("CollectiveName")) or " ".join(
            part for part in (author.findtext("LastName"), author.findtext("Initials")) if part
        )
        if name:
            authors.append(name)
    abstract = []
    for paragraph in article.findall("Abstract/AbstractText"):
        label = paragraph.get("Label", "")
        body = _text(paragraph)
        if body:
            abstract.append(f"{label}\n{body}" if label and label != "UNLABELLED" else body)
    links = citation.findall("CommentsCorrectionsList/CommentsCorrections")
    types = {_text(t) for t in article.findall("PublicationTypeList/PublicationType")}
    return {
        "id": pmid,
        "title": _text(article.find("ArticleTitle")) or _text(article.find("VernacularTitle")),
        "authors": ", ".join(authors),
        "venue": _text(article.find("Journal/ISOAbbreviation"))
        or _text(article.find("Journal/Title")),
        "published": published,
        "doi": doi,
        "pmcid": pmcid if PMCID.fullmatch(pmcid) else "",
        "abstract": "\n\n".join(abstract),
        "status": _status(types, {ref.get("RefType") for ref in links}),
        "related": [
            {"id": ref.findtext("PMID"), "relation": ref.get("RefType")}
            for ref in links
            if ref.get("RefType") and PMID.fullmatch(ref.findtext("PMID", ""))
        ],
        "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
    }


def _articles(ids):
    url = _url("efetch", id=",".join(ids), retmode="xml")
    raw = fetch(url)
    root = parse_xml(raw)
    if root.tag != "PubmedArticleSet" or root.find("ERROR") is not None:
        raise ValueError("PubMed could not retrieve these citations.")
    articles = {}
    for record in root:
        item = _metadata(record)
        if item:
            if item["id"] not in ids or item["id"] in articles:
                raise ValueError("PubMed returned an unexpected or duplicate PMID.")
            articles[item["id"]] = item
    return articles, url, raw


def get_publication(key: str) -> tuple[dict, str, bytes]:
    """Fetch a single citation for archiving without other search hits in the source bytes."""
    if not isinstance(key, str) or not PMID.fullmatch(key):
        raise ValueError("A valid numeric PMID is required.")
    articles, url, raw = _articles([key])
    if key not in articles:
        raise ValueError("No journal citation was returned for this PMID.")
    return articles[key], url, raw


def search(query: str, page: int = 1) -> dict:
    if type(page) is not int or not 1 <= page <= 10000 // PAGE_SIZE:
        raise ValueError("PubMed search pages must be between 1 and 1000.")
    term, field, target = _term(query)
    url = _url(
        "esearch",
        term=term,
        retmode="json",
        sort="relevance",
        retstart=(page - 1) * PAGE_SIZE,
        retmax=PAGE_SIZE,
    )
    payload = fetch(url)
    try:
        result = json.loads(payload)["esearchresult"]
        total = int(result["count"])
        ids = result["idlist"]
    except (KeyError, ValueError, TypeError) as error:
        raise ValueError(
            "Invalid response from PubMed search. Try a more specific query."
        ) from error
    if (
        total < 0
        or not isinstance(ids, list)
        or len(ids) > PAGE_SIZE
        or any(not isinstance(key, str) or not PMID.fullmatch(key) for key in ids)
    ):
        raise ValueError("Invalid PubMed search result identifiers.")
    articles = _articles(ids)[0] if ids else {}
    # PubMed normalizes punctuation in searches. Confirm exact identifiers in the returned records.
    items = [articles[key] for key in ids if key in articles]
    if field:
        items = [item for item in items if item[field].casefold() == target.casefold()]
        if total <= PAGE_SIZE and page == 1:
            total = len(items)
    return {"items": items, "total": total}
