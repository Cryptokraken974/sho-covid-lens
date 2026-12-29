"""Public ClinicalTrials.gov study metadata for the trial integrity dashboard.

Run python scripts/trial_register.py to refresh from the live v2 API.
Use --snapshots DIR to replay the original three *-mapping.json study lists.
Use --output FILE to compare a refresh before replacing the published JSON.

A brand marks a search match, including comparators, combinations and other
sponsors. Intervention terms can miss records and match related products.
A results module or a stated plan to share individual participant data does
not establish that raw clinical files are available for public download.
"""

import argparse
import json
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

API = "https://clinicaltrials.gov/api/v2/studies"
OUTPUT = Path(__file__).resolve().parents[1] / "data/trial-integrity/registry.json"
SEARCHES = {
    "Pfizer": (
        "pfizer",
        "BNT162b2 OR BNT162b1 OR tozinameran OR Comirnaty OR BNT162 OR BNT162b2s01 OR BNT162b2s02",
    ),
    "Moderna": (
        "moderna",
        "mRNA-1273 OR elasomeran OR Spikevax OR mRNA1273 OR mRNA-1273.222",
    ),
    "AstraZeneca": (
        "az",
        'AZD1222 OR "ChAdOx1 nCoV-19" OR Vaxzevria OR Covishield OR ChAdOx1-S',
    ),
}
FIELDS = "NCTId,BriefTitle,LeadSponsorName,OverallStatus,HasResults,IPDSharing"


def request(params):
    url = API + "?" + urlencode(params)
    for attempt in range(3):
        try:
            with urlopen(url, timeout=60) as response:
                return json.load(response)
        except (URLError, TimeoutError) as error:
            if attempt == 2 or (
                isinstance(error, HTTPError)
                and error.code not in (429, 500, 502, 503, 504)
            ):
                raise
            time.sleep(2 ** (attempt + 1))


def download(expression):
    params = {
        "query.intr": expression,
        "filter.advanced": "AREA[StudyType]INTERVENTIONAL",
        "fields": FIELDS,
        "pageSize": 750,
        "countTotal": "true",
    }
    studies, tokens = [], set()
    expected = None
    while True:
        page = request(params)
        if expected is None:
            expected = page["totalCount"]
        if page.get("totalCount", expected) != expected:
            raise ValueError("Registry changed during pagination. Retry the search.")
        studies.extend(page["studies"])
        token = page.get("nextPageToken")
        if not token:
            break
        if token in tokens or not page["studies"]:
            raise ValueError("Incomplete registry pagination")
        tokens.add(token)
        params["pageToken"] = token
        time.sleep(1)
    if len(studies) != expected or not studies:
        raise ValueError("Incomplete registry response")
    return studies


def public_text(value):
    text = " ".join(value.split())
    if not text or re.search(r"@|https?://|<[/a-zA-Z]|[\x00-\x1f]", text):
        raise ValueError("Review registry text before publication")
    return text


def project(study):
    protocol = study["protocolSection"]
    identity = protocol["identificationModule"]
    number = identity["nctId"]
    sponsor = protocol["sponsorCollaboratorsModule"]["leadSponsor"]["name"]
    plan = protocol.get("ipdSharingStatementModule", {}).get(
        "ipdSharing", "UNSPECIFIED"
    )
    status = protocol["statusModule"]["overallStatus"]
    if not re.fullmatch(r"NCT[0-9]{8}", number) or not re.fullmatch(r"[A-Z_]+", status):
        raise ValueError("Invalid trial ID or status")
    if (
        plan not in {"YES", "NO", "UNDECIDED", "UNSPECIFIED"}
        or type(study["hasResults"]) is not bool
    ):
        raise ValueError("Unknown sharing plan or results flag")
    return {
        "id": number,
        "name": public_text(identity["briefTitle"]),
        "sponsor": public_text(sponsor),
        "brands": [],
        "status": status,
        "results": study["hasResults"],
        "plan": plan,
    }


def build(snapshots=None):
    records = {}
    for brand, (slug, expression) in SEARCHES.items():
        if snapshots is None:
            studies = download(expression)
        else:
            studies = json.loads(
                (snapshots / f"{slug}-mapping.json").read_text(encoding="utf-8")
            )
            if not isinstance(studies, list) or not studies:
                raise ValueError("Empty or invalid study list")
        for study in studies:
            row = project(study)
            # Exclude verified false positives for fentanyl, ticagrelor,
            # ChAdOx1 MERS and ChAdOx1 HBV in the intervention index.
            if row["id"] in {
                "NCT03105115",
                "NCT03092076",
                "NCT04170829",
                "NCT04297917",
            }:
                continue
            existing = records.setdefault(row["id"], row)
            if brand in existing["brands"] or existing != {
                **row,
                "brands": existing["brands"],
            }:
                raise ValueError("Duplicate or conflicting result for " + row["id"])
            existing["brands"].append(brand)
    return [records[key] for key in sorted(records)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    records = build(args.snapshots)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"{len(records)} unique trials, {sum(r['results'] for r in records)} with registry results"
    )


if __name__ == "__main__":
    main()
