"""Reproduce the published numerical screen offline, one source at a time.

From research, run python -m scripts.trial_scan INPUTS --id pfizer-lb --id az-blood.
Place owner-only copies named <id>.<format> in INPUTS. Omit --id for all files.
Each JSON line reports a comparison with the complete published aggregate.
"""

import argparse
import json
import re
import sys
import warnings
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lens.trial_numbers import inspect_checked

MANIFEST = Path(__file__).resolve().parents[1] / "data/trial-integrity/files.json"


def verify(folder, entry):
    """Report only public IDs and aggregate counts, including on reader errors."""
    source = {"sha256": entry["sha256"], "domain": entry["domain"]}
    expected = entry["report"]
    if "selection" in expected:
        source["selection"] = expected["selection"]
    path = folder / f"{entry['id']}.{entry['format']}"
    try:
        if not path.is_file():
            return {"status": "missing"}
        with warnings.catch_warnings():
            # Third-party readers can include source contents in their warnings.
            warnings.simplefilter("ignore")
            actual = inspect_checked(path, source)
    except ValueError as exc:
        known = {
            "Use owner-only input permissions": "unsafe-permissions",
            "Check file integrity": "checksum-mismatch",
            "Input changed": "changed-during-scan",
        }
        return {"status": known.get(str(exc), "scan-failed")}
    except Exception:  # noqa: BLE001 - prevent parser messages exposing input records
        # Never pass parser diagnostics or filesystem paths through to stdout.
        return {"status": "scan-failed"}
    return {
        "status": "verified" if actual == expected else "report-mismatch",
        **{k: actual[k] for k in ("values", "prefixes", "windows", "checks", "flags")},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, help="directory of owner-only input files")
    parser.add_argument(
        "--id", action="append", help="published ID to check (repeatable)"
    )
    args = parser.parse_args(argv)
    try:
        entries = json.loads(MANIFEST.read_text(encoding="utf-8"))
        sources = {r["id"]: r for r in entries}
        if (
            not sources
            or len(sources) != len(entries)
            or any(
                not re.fullmatch(r"[a-z0-9-]+", key)
                or entry["format"] not in {"xpt", "jmp", "csv", "tsv", "xlsx"}
                for key, entry in sources.items()
            )
        ):
            raise ValueError
    except (OSError, KeyError, TypeError, ValueError):
        parser.error("Cannot read the published file manifest")
    selected = dict.fromkeys(args.id or sources)
    if selected.keys() - sources.keys():
        parser.error("Unknown file ID. See data/trial-integrity/files.json")
    failed = False
    for key in selected:
        result = verify(args.inputs, sources[key])
        print(json.dumps({"id": key, **result}), flush=True)
        if result["status"] != "verified":
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
