"""Local corpus acquisition. CLI and web requests use the same commands."""

import argparse
import base64
import json
import re
import sqlite3
import sys

from . import archive, publications, registry
from .extract import extract_jats
from .transport import fetch

VERSION = "1"
KEY = re.compile(r"(?:[1-9][0-9]{0,8}|NCT[0-9]{8})")
# The two ACTIV-6 article versions share a PMID. The preprint is separate from PubMed.
STARTER = (
    "36807465",
    "38754014",
    "33165621",
    "32492293",
    "32205204",
    "39730229",
    "32450107",
    "32511943",
    "NCT04885530",
    "NCT04332991",
    "NCT04308668",
    "NCT04381936",
    "33031652",
)


def search(query, page=1):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 500:
        raise ValueError("Enter a title, search terms or an identifier.")
    if type(page) is not int or page < 1:
        raise ValueError("Invalid page.")
    nct = re.fullmatch(
        r"(?:https://clinicaltrials.gov/study/)?(NCT[0-9]{8})/?(?:\?[^ ]*)?", query.strip(), re.I
    )
    if nct:
        return {
            "items": [registry.get_registry(nct[1].upper())[0]] if page == 1 else [],
            "total": 1,
        }
    if re.match(r"^NCT\d", query.strip(), re.I):
        raise ValueError("Enter the complete eight-digit NCT identifier.")
    return publications.search(query, page)


def _article(meta):
    pmcid = meta["pmcid"]
    if not publications.PMCID.fullmatch(pmcid):
        raise ValueError("No PMC identifier was supplied by PubMed.")
    url = (
        "https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/?verb=GetRecord&identifier="
        f"oai:pubmedcentral.nih.gov:{pmcid[3:]}&metadataPrefix=pmc"
    )
    raw = fetch(url)
    parsed = extract_jats(raw)
    ids = parsed.pop("ids")
    if ids.get("pmcid") != pmcid or ids.get("pmid", meta["id"]) != meta["id"]:
        raise ValueError("PMC returned conflicting or incomplete article identifiers.")
    if ids.get("doi") and meta["doi"] and ids["doi"].casefold() != meta["doi"].casefold():
        raise ValueError("PMC and PubMed DOIs differ. Check the original sources.")
    if not any(s["locator"].startswith("body") for s in parsed["sections"]):
        raise ValueError("No article body could be extracted from the PMC record.")
    return parsed, (url, raw)


def acquire(key):
    if not isinstance(key, str) or not KEY.fullmatch(key):
        raise ValueError("Import requires a PMID or NCT identifier.")
    if key.startswith("NCT"):
        meta, url, raw, parsed = registry.get_registry(key)
        files = {"registry": (url, raw)}
        record = dict(meta, **parsed, coverage="registry", license="", article_abstract="")
    else:
        meta, url, raw = publications.get_publication(key)
        files = {"citation": (url, raw)}
        record = dict(
            meta,
            coverage="abstract" if meta["abstract"] else "metadata",
            license="",
            article_abstract="",
            sections=[],
            tables=[],
            supplements=[],
            warnings=[],
        )
        try:
            article, files["article"] = _article(meta)
            # Keep both abstracts. PubMed may describe an earlier edition than the XML.
            record["article_abstract"] = article.pop("abstract")
            record.update(article, coverage="full_text")
        except ValueError as error:
            record["warnings"].append(str(error))
    if record["id"] != key:
        raise ValueError("The provider returned an unexpected identifier.")
    record["extractor"] = VERSION
    return archive.save(record, files)


def dispatch(request):
    if not isinstance(request, dict):
        raise ValueError("Invalid request.")
    action = request.get("action")
    if action == "list":
        return {"items": archive.listing()}
    if action == "search":
        return search(request.get("query"), request.get("page", 1))
    key = request.get("id")
    if not isinstance(key, str) or not KEY.fullmatch(key):
        raise ValueError("Invalid source ID.")
    if action == "import":
        return acquire(key)
    revision = request.get("revision")
    if revision is not None and (type(revision) is not int or not 1 <= revision <= 2147483647):
        raise ValueError("Invalid version number.")
    if action == "read":
        return archive.detail(key, revision)
    if action == "raw" and revision and request.get("kind") in ("citation", "registry", "article"):
        raw = archive.raw_object(key, revision, request["kind"])
        return {"bytes": base64.b64encode(raw).decode("ascii")}
    raise ValueError("Unsupported corpus action.")


def resolve(value):
    key = value.strip().upper()
    if KEY.fullmatch(key):
        return key
    found = search(value)
    if found["total"] != 1 or len(found["items"]) != 1:
        raise ValueError("Provide a unique citation identifier. Use search for multiple matches.")
    return found["items"][0]["id"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("bridge", help="Serve one local JSON request on stdin")
    commands.add_parser("list")
    commands.add_parser(
        "seed", help="Collect the papers, notices and registrations used in the benchmarks"
    )
    commands.add_parser("refresh", help="Check each saved source for changes")
    find = commands.add_parser("search")
    find.add_argument("query")
    find.add_argument("--page", type=int, default=1)
    commands.add_parser("import").add_argument("ids", nargs="+")
    show = commands.add_parser("read")
    show.add_argument("id")
    show.add_argument("--revision", type=int)
    args = parser.parse_args()
    if args.action in {"seed", "refresh", "import"}:
        ids = (
            STARTER
            if args.action == "seed"
            else (args.ids if args.action == "import" else [r["id"] for r in archive.listing()])
        )
        failed = 0
        for value in dict.fromkeys(ids):
            try:
                result = acquire(resolve(value))
                item = result["item"]
                print(
                    item["id"],
                    "saved" if result["changed"] else "unchanged",
                    "v" + str(item["revision"]),
                    item["coverage"],
                    item["section_count"],
                    "sections,",
                    item["table_count"],
                    "tables",
                    flush=True,
                )
            except ValueError as error:
                failed += 1
                print(value, str(error), file=sys.stderr)
        return int(failed > 0)
    try:
        request = json.load(sys.stdin) if args.action == "bridge" else vars(args)
        result = dispatch(request)
    except ValueError as error:
        print(json.dumps({"error": str(error)}))
        return 0 if args.action == "bridge" else 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (sqlite3.Error, OSError) as exc:
        print("Local storage failure:", str(exc), file=sys.stderr)
        sys.exit(1)
