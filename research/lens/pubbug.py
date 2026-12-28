"""Replay selected numeric proofs using the pinned offline PubBug calculator."""

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

REVISION = "bcc1caa090725979751f8b8b1f119720918ccbdb"
SOURCE_SHA256 = "7b073a745a4059b858653fcaa0daeb46e57ac89a68010ca1cea7019491c0513e"
_VENDOR = Path(__file__).resolve().parents[1] / "vendor" / "pubbug"
_FILES = ("proof.mts", "forensics/statcheck.mts", "replay.mjs")
_BATCH = 512
_METHODS = (
    "percent",
    "frequency",
    "ciBound",
    "oddsRatio2x2",
    "sum",
    "difference",
    "ratio",
    "product",
)
_REPORTED = re.compile(r"-?(?:[0-9]{1,13}(?:\.[0-9]{1,9})?|\.[0-9]{1,9})")


def _proof(value):
    """Only numeric fields cross the boundary. Keep trailing zeroes in the reported value."""
    if not isinstance(value, dict):
        return None
    inputs = value.get("inputs")
    reported = value.get("reported")
    if (
        value.get("method") not in _METHODS
        or value.get("operator") != "="
        or not isinstance(reported, str)
        or not _REPORTED.fullmatch(reported)
        or not isinstance(inputs, list)
        or not 1 <= len(inputs) <= 4
        or not all(type(n) in (int, float) and abs(n) <= 10**12 for n in inputs)
    ):
        return None
    return {"method": value["method"], "operator": "=", "inputs": inputs, "reported": reported}


def _run(node, batch):
    args = [
        node,
        "--permission",
        "--allow-fs-read=.",
        "--experimental-strip-types",
        "--max-old-space-size=64",
        "replay.mjs",
    ]
    payload = json.dumps([_proof(p) for p in batch], allow_nan=False).encode("ascii")

    def invoke():
        return subprocess.run(
            args, cwd=_VENDOR, env={}, input=payload, capture_output=True, timeout=5
        )

    proc = invoke()
    if proc.returncode and b"bad option: --permission" in proc.stderr:
        # Node 22.12 used the experimental name for the same permission model.
        args[1] = "--experimental-permission"
        proc = invoke()
    proc.check_returncode()
    rows = json.loads(proc.stdout)
    if not isinstance(rows, list) or len(rows) != len(batch):
        raise ValueError("Unexpected PubBug result count")
    for row in rows:
        if not (
            isinstance(row, dict)
            and all(isinstance(row.get(k), str) for k in ("formula", "result", "error"))
            and all(isinstance(row.get(k), bool) for k in ("mismatch", "inconclusive"))
        ):
            raise ValueError("Invalid PubBug result")
    return rows


def _unavailable(proofs, error):
    return [
        {"result": "", "formula": "", "mismatch": False, "inconclusive": True, "error": error}
        for _ in proofs
    ]


def replay(proofs: list[dict]) -> list[dict]:
    """Return one result per input, in order. Never turn a failed replay into agreement."""
    if not proofs:
        return []
    try:
        digest = hashlib.sha256(b"".join((_VENDOR / file).read_bytes() for file in _FILES))
    except OSError:
        return _unavailable(proofs, "The pinned PubBug files could not be read.")
    if digest.hexdigest() != SOURCE_SHA256:
        return _unavailable(proofs, "PubBug source integrity check failed.")
    node = shutil.which("node")
    if not node:
        return _unavailable(proofs, "PubBug requires Node.js 22.12 or later.")
    results = []
    for start in range(0, len(proofs), _BATCH):
        try:
            results.extend(_run(node, proofs[start : start + _BATCH]))
        except (OSError, ValueError, subprocess.SubprocessError):
            results.extend(_unavailable(proofs[start:], "The PubBug calculation did not finish."))
            break
    return results
