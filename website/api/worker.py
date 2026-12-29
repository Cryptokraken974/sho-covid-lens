"""One private intake cycle. Keep the queue CLI outside public web directories."""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def exchange(action, data=None):
    if action not in {"claim", "finish"}:
        raise ValueError("Unknown action")
    # No user-submitted field ever enters a command or argument list.
    command = shlex.split(os.environ["CVL_QUEUE_COMMAND"]) + [action]
    request = json.dumps(data, ensure_ascii=False).encode() if data else b""
    p = subprocess.run(
        command, input=request, capture_output=True, timeout=60, check=True
    )
    return json.loads(p.stdout)


def run():
    os.umask(0o077)
    for _ in range(3):
        work = exchange("claim")
        if not work:
            return
        job = work["job"]
        try:
            result = json.loads(
                subprocess.run(
                    [sys.executable, "-m", "lens.intake"],
                    cwd=ROOT / "research",
                    capture_output=True,
                    check=True,
                    input=json.dumps(job, ensure_ascii=False).encode(),
                    timeout=150,
                ).stdout
            )
        except (ValueError, OSError, subprocess.SubprocessError):
            result = {
                "status": "failed",
                "summary": "The screening process timed out or stopped. Retry or assess manually.",
            }
        exchange("finish", {"id": job["id"], "lease": work["lease"], "result": result})


if __name__ == "__main__":
    try:
        run()
    except (KeyError, OSError, ValueError, TypeError, subprocess.SubprocessError):
        # Keep study data and transport details out of system logs.
        sys.exit(
            "Intake unavailable. Check the queue connection and local installation."
        )
