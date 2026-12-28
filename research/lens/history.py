"""Store dated ClinicalTrials.gov v2 JSON files separately from live registry captures.

The dates come from the supplied file. The digest identifies the local bytes. Neither
proves that this is an original or complete edition of the registration.
"""

import argparse
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys

from . import archive, registry


MAX_SIZE = 4 * 1024 * 1024
_MODULES = (
    "statusModule",
    "designModule",
    "outcomesModule",
    "eligibilityModule",
    "armsInterventionsModule",
)
_SCHEMA = """
CREATE TABLE IF NOT EXISTS registration_imports (
    id TEXT NOT NULL, sha256 TEXT NOT NULL, posted TEXT NOT NULL,
    first_posted TEXT NOT NULL, submitted TEXT NOT NULL,
    captured TEXT NOT NULL, payload BLOB NOT NULL,
    PRIMARY KEY (id,sha256)
);
CREATE TRIGGER IF NOT EXISTS protect_registration_import_update
BEFORE UPDATE ON registration_imports
BEGIN SELECT RAISE(ABORT, 'immutable registration import'); END;
CREATE TRIGGER IF NOT EXISTS protect_registration_import_delete
BEFORE DELETE ON registration_imports
BEGIN SELECT RAISE(ABORT, 'immutable registration import'); END;
"""


def _validate_id(nct):
    if not isinstance(nct, str) or not re.fullmatch(r"NCT[0-9]{8}", nct):
        raise ValueError("Expected NCT followed by eight digits.")


def _unique_keys(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate JSON field.")
    return data


def _study(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_SIZE:
        raise ValueError("Supply one nonempty JSON file up to 4 MiB.")
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_keys)
        # Reject non-finite numbers and unmatched surrogate escapes before storage.
        archive.encode(data).encode("utf-8")
    except (ValueError, RecursionError, OverflowError) as exc:
        raise ValueError("Expected valid UTF-8 JSON with unique fields.") from exc
    if isinstance(data, dict) and "studies" in data:
        if "protocolSection" in data or not isinstance(data["studies"], list):
            raise ValueError("The study wrapper is ambiguous.")
        data = data["studies"]
    if isinstance(data, list) and len(data) == 1:
        data = data[0]
    if not isinstance(data, dict) or not isinstance(data.get("protocolSection"), dict):
        raise ValueError("Choose exactly one ClinicalTrials.gov v2 study with a protocolSection.")
    return data["protocolSection"]


def _day(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("A complete registry date is required (YYYY-MM-DD).")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Invalid calendar date in registration.") from exc
    return value


def _posted(status, field):
    stamp = registry._object(status, field)
    if stamp.get("type", "ACTUAL") != "ACTUAL":
        raise ValueError("An estimated date cannot establish when a registration was posted.")
    return _day(stamp.get("date"))


def _strings(section, *fields):
    for key in fields:
        if key in section and not isinstance(section[key], str):
            raise ValueError(f"Expected a string in registration field {key}.")


def _validate_fields(protocol):
    # The comparison routines consume strings and role arrays, never flattened numbers or objects.
    _strings(protocol["identificationModule"], "briefTitle", "officialTitle")
    _strings(
        protocol.get("eligibilityModule", {}), "minimumAge", "maximumAge", "eligibilityCriteria"
    )
    design = protocol.get("designModule", {})
    info = registry._object(design, "designInfo")
    _strings(info, "interventionModelDescription", "allocation", "interventionModel")
    masking = registry._object(info, "maskingInfo")
    _strings(masking, "masking", "maskingDescription")
    roles = masking.get("whoMasked", [])
    if not isinstance(roles, list) or not all(isinstance(role, str) for role in roles):
        raise ValueError("Invalid masked roles in registration.")
    enrollment = registry._object(design, "enrollmentInfo")
    _strings(enrollment, "type")
    if "count" in enrollment and (type(enrollment["count"]) is not int or enrollment["count"] < 0):
        raise ValueError("Invalid enrollment count in registration.")
    for group in ("primaryOutcomes", "secondaryOutcomes", "otherOutcomes"):
        for outcome in registry._items(protocol.get("outcomesModule", {}), group):
            _strings(outcome, "measure", "timeFrame", "description")
    for group in registry._items(protocol.get("armsInterventionsModule", {}), "armGroups"):
        _strings(group, "label", "type")


def _parse(nct, raw):
    original = _study(raw)
    identity = registry._object(original, "identificationModule")
    if identity.get("nctId") != nct:
        raise ValueError("The registration identifier does not match the selected trial.")
    protocol = {name: registry._object(original, name) for name in _MODULES if name in original}
    protocol["identificationModule"] = {
        key: identity[key] for key in ("nctId", "briefTitle", "officialTitle") if key in identity
    }
    # Keep contact, location, results and sponsor details out of the analysis projection.
    status = protocol.get("statusModule", {})
    if not status.get("lastUpdatePostDateStruct"):
        raise ValueError(
            "Missing last update posting date. The first posting date alone cannot date this version."
        )
    posted = _posted(status, "lastUpdatePostDateStruct")
    first = (
        _posted(status, "studyFirstPostDateStruct") if "studyFirstPostDateStruct" in status else ""
    )
    submitted = _day(status["lastUpdateSubmitDate"]) if "lastUpdateSubmitDate" in status else ""
    if (
        first > posted
        or submitted > posted
        or posted > datetime.now(timezone.utc).date().isoformat()
    ):
        raise ValueError("The registration dates are inconsistent or in the future.")
    if not any(protocol.get(k) for k in _MODULES[1:]):
        raise ValueError("No protocol outcomes, design, eligibility or arms were supplied.")
    # Validate selected fields using the same structure as the live registry reader.
    _validate_fields(protocol)
    registry._extract({}, protocol)
    return protocol, {"posted": posted, "submitted": submitted, "first_posted": first}


def _summary(row):
    summary = {
        k: row[k] for k in ("id", "sha256", "posted", "first_posted", "submitted", "captured")
    }
    summary["url"] = f"https://clinicaltrials.gov/study/{row['id']}?tab=history"
    return summary


def import_snapshot(nct: str, raw: bytes) -> dict:
    """Save exact user-supplied bytes once without altering the current source."""
    _validate_id(nct)
    _, dates = _parse(nct, raw)
    digest = sha256(raw).hexdigest()
    captured = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    with archive.connection() as db:
        db.executescript(_SCHEMA)
        db.execute(
            """INSERT INTO registration_imports
                   (id,sha256,posted,first_posted,submitted,captured,payload)
                   VALUES (?,?,?,?,?,?,?) ON CONFLICT(id,sha256) DO NOTHING""",
            (
                nct,
                digest,
                dates["posted"],
                dates["first_posted"],
                dates["submitted"],
                captured,
                raw,
            ),
        )
        row = db.execute(
            "SELECT * FROM registration_imports WHERE id=? AND sha256=?", (nct, digest)
        ).fetchone()
        if row["payload"] != raw:
            raise ValueError("Registration integrity check failed.")
        return _summary(row)


def status(nct: str) -> dict:
    """List file metadata, keeping same-day versions distinct without asserting order."""
    _validate_id(nct)
    with archive.connection() as db:
        db.executescript(_SCHEMA)
        rows = db.execute(
            """SELECT id,sha256,posted,first_posted,submitted,captured
            FROM registration_imports WHERE id=? ORDER BY posted, submitted, sha256""",
            (nct,),
        )
        return {"id": nct, "versions": [_summary(row) for row in rows]}


def _read(nct, digest):
    _validate_id(nct)
    if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Invalid registration digest.")
    with archive.connection() as db:
        db.executescript(_SCHEMA)
        row = db.execute(
            "SELECT * FROM registration_imports WHERE id=? AND sha256=?", (nct, digest)
        ).fetchone()
    if row is None:
        raise ValueError("No matching imported registration for this trial.")
    if sha256(row["payload"]).hexdigest() != digest:
        raise ValueError("Registration integrity check failed.")
    return row


def load(nct: str, digest: str) -> dict:
    """Return only the protocol fields used for comparison plus import provenance."""
    row = _read(nct, digest)
    protocol, dates = _parse(nct, row["payload"])
    if any(row[key] != value for key, value in dates.items()):
        raise ValueError("Registration dates failed the integrity check.")
    return {"protocolSection": protocol, "summary": _summary(row)}


def raw(nct: str, digest: str) -> bytes:
    """Explicit download only. An original public study file may include contacts."""
    return _read(nct, digest)["payload"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("list", "import", "read"):
        cmd = commands.add_parser(action)
        cmd.add_argument("nct")
        if action == "import":
            cmd.add_argument("file", type=Path)
        elif action == "read":
            cmd.add_argument("digest")
    args = parser.parse_args()
    try:
        if args.action == "import":
            with args.file.open("rb") as source:
                result = import_snapshot(args.nct, source.read(MAX_SIZE + 1))
        elif args.action == "list":
            result = status(args.nct)
        else:
            result = load(args.nct, args.digest)
        print(archive.encode(result))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(
            str(exc) if isinstance(exc, ValueError) else "Cannot read file or registration store.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
