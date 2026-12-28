"""Small bounded, serial HTTP transport for the approved public data hosts."""

from contextlib import contextmanager
import fcntl
import http.client
import os
from pathlib import Path
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

ALLOWED = {
    "eutils.ncbi.nlm.nih.gov",
    "pmc.ncbi.nlm.nih.gov",
    "pmc-oa-opendata.s3.amazonaws.com",
    "clinicaltrials.gov",
    "cdn.clinicaltrials.gov",
}
LIMIT = 12 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[1]


def store_dir():
    return Path(os.environ.get("LENS_DATA_DIR") or ROOT / "data" / "raw")


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


@contextmanager
def _serial():
    # The Next app may serve several local requests at once. Coordinate with CLI runs too.
    directory = store_dir()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / "requests.lock").open("a+") as lock:
        deadline = time.monotonic() + 15
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    raise ValueError(
                        "A collection request is still in progress. Try again shortly."
                    )
                time.sleep(0.1)
        lock.seek(0)
        delay = min(0.4, float(lock.read() or "0") + 0.4 - time.monotonic())
        if delay > 0:
            time.sleep(delay)
        lock.seek(0)
        lock.truncate()
        lock.write(str(time.monotonic()))
        lock.flush()
        yield


def fetch(url: str) -> bytes:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in ALLOWED:
        raise ValueError("Unsupported data provider.")
    request = urllib.request.Request(
        url, headers={"User-Agent": "Sho-COVID-Lens/0.4 (local research tool)"}
    )
    client = urllib.request.build_opener(NoRedirects)
    for attempt in range(2):
        try:
            with _serial(), client.open(request, timeout=12) as res:
                raw = res.read(LIMIT + 1)
                if len(raw) > LIMIT:
                    raise ValueError("Response exceeds the 12 MiB import limit.")
                if not raw:
                    raise ValueError("The provider returned an empty document.")
                return raw
        except urllib.error.HTTPError as error:
            status = error.code
            unavailable = (
                parsed.netloc == "pmc.ncbi.nlm.nih.gov"
                and status == 400
                and b'code="cannotDisseminateFormat"' in error.read(2048)
            )
            error.close()
            if unavailable:
                raise ValueError(
                    "PMC does not supply reusable full text for this record."
                ) from error
            if attempt or status not in (429, 500, 502, 503, 504):
                raise ValueError(f"{parsed.netloc} returned HTTP {status}.") from error
        except (
            urllib.error.URLError,
            TimeoutError,
            ConnectionError,
            http.client.HTTPException,
        ) as error:
            if attempt:
                raise ValueError(f"Unable to reach {parsed.netloc}. Try again later.") from error
        time.sleep(1.0)
    raise ValueError("The provider did not respond.")
