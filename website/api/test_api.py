"""Loopback integration tests for the paper inbox and private worker.

The PHP application and the command-line queue share a disposable SQLite
directory. No request goes to the deployed service or a bibliographic provider.
"""

import http.client
import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORT = "mortality-audit"
INDEXED = {
    "id": "earlier-paper",
    "title": "An existing assessed paper on mortality and the duration of follow-up",
    "url": "https://doi.org/10.1234/first",
    "doi": "10.1234/first",
    "pmid": "12345678",
    "pmcid": "PMC1234",
    "aliases": ["https://example.org/studies/first"],
    "reports": [REPORT],
    "stage": "Assessed",
}
SUBMITTED = {
    "title": "A study of reporting windows and recorded hospital visits",
    "source": "10.9876/SECOND",
    "report": REPORT,
    "reason": "Private reason for checking the original analysis",
    "consent": True,
    "website": "",
}
ANALYSIS = {
    "status": "review",
    "summary": "Private calculation results and working assumptions",
    "coverage": "abstract",
    "identifiers": ["PMID:87654321", "10.9876/second", "PMC4567"],
    "reports": [REPORT],
}
NOTE = "Private assessment notes for the reviewer"


class Service(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        web = self.root / "public"
        self.path = web / "covid19"
        self.path.mkdir(parents=True)
        self.store = self.root / "covid19-papers"
        self.db = self.store / "papers.sqlite"
        shutil.copy(HERE / "papers.php", self.path)
        shutil.copy(HERE / "queue.php", self.root)
        (self.path / "catalogue.json").write_text(
            json.dumps({"papers": [INDEXED], "reports": {REPORT: "Mortality audit"}})
        )
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("CVL_")}
        self.password = secrets.token_urlsafe(27)
        self.cookie = ""
        self.csrf = ""
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        host = f"127.0.0.1:{self.port}"
        self.origin = "http://" + host
        self.server = subprocess.Popen(
            ["php", "-S", host, "-t", str(web)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=self.root,
            env=self.env,
        )
        self.addCleanup(self.close_server)
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=1):
                    break
            except OSError:
                time.sleep(0.02)
        else:
            self.fail("Server failed to start")
        self.nonce = self.call()["nonce"]

    def close_server(self):
        self.server.terminate()
        self.server.wait(timeout=4)

    def call(self, data=None, code=200, *, admin=False, headers=None, method=None):
        h = {"Content-Type": "application/json", "Origin": self.origin}
        if admin:
            h["Cookie"] = self.cookie
        h.update(headers or {})
        body = json.dumps(data).encode() if data is not None else None
        with closing(
            http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        ) as client:
            client.request(
                method or ("GET" if data is None else "POST"),
                "/covid19/papers.php",
                body,
                h,
            )
            response = client.getresponse()
            raw = response.read()
            self.assertEqual(response.status, code, raw)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
            self.assertNotIn(str(self.root).encode(), raw)
            self.assertNotIn(self.password.encode(), raw)
            cookie = response.getheader("Set-Cookie")
            if cookie:
                self.assertIn(data["action"], ["login", "logout", "rotate"])
                self.assertIn("HttpOnly", cookie)
                self.assertIn("SameSite=Strict", cookie)
                self.assertIn("Path=/covid19/", cookie)
            if code == 200 and data and data.get("action") == "login":
                self.assertRegex(cookie, r"^cvlp=[a-f0-9]{64};")
                self.cookie = cookie.split(";", 1)[0]
            out = json.loads(raw)
            if code >= 400:
                self.assertIn("error", out)
            return out

    def cli(self, action, payload=None, *, error=False):
        body = payload if isinstance(payload, str) else json.dumps(payload)
        proc = subprocess.run(
            ["php", "queue.php", action],
            cwd=self.root,
            env=self.env
            | {
                "CVL_API": str(self.path / "papers.php"),
                "CVL_PAPERS_DIR": str(self.store),
            },
            input=body.encode(),
            check=False,
            capture_output=True,
            timeout=10,
        )
        if error:
            self.assertNotEqual(proc.returncode, 0)
            return None
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def login(self, *, setup=True):
        if setup:
            self.assertEqual(self.cli("init", self.password), {"ok": True})
        self.csrf = self.call({"action": "login", "password": self.password})["csrf"]
        self.assertRegex(self.csrf, "^[a-f0-9]{64}$")

    def check(self, source, code=200):
        return self.call(
            {"action": "check", "nonce": self.nonce, "source": source}, code
        )

    def form(self, **changes):
        item = SUBMITTED | changes
        token = self.check(item["source"])["token"]
        return dict(item, action="submit", nonce=self.nonce, token=token)

    def wait_for_form(self):
        # Exercise the actual minimum visit time without a test-only API bypass.
        time.sleep(max(0, int(self.nonce.split(".")[0]) + 3.05 - time.time()))

    def listing(self):
        response = self.call({"action": "list"}, admin=True)
        self.assertEqual(response["csrf"], self.csrf)
        self.assertNotIn("lease", response)
        for row in response["items"]:
            self.assertNotIn("lease", row)
        return response["items"]

    def decide(self, item, action, code=200, **changes):
        payload = {
            "action": action,
            "id": item["id"],
            "rev": item["rev"],
            "csrf": self.csrf,
            "targets": item["targets"],
            "reports": item["reports"],
            "notes": NOTE,
        }
        return self.call(payload | changes, code, admin=True)

    def finish(self, claim, result=ANALYSIS):
        return self.cli(
            "finish",
            {"id": claim["job"]["id"], "lease": claim["lease"], "result": result},
        )

    def assert_private(self, public):
        raw = json.dumps(public)
        for disallowed in [
            NOTE,
            ANALYSIS["summary"],
            SUBMITTED["reason"],
            "history",
            "title_key",
            "csrf",
            "lease",
            "coverage",
        ]:
            self.assertNotIn(disallowed, raw)

    def test_authentication_session_rotation_and_logout(self):
        self.call({"action": "list"}, 401)
        self.call({"action": "login", "password": self.password}, 401)
        self.login()
        self.cli("init", secrets.token_urlsafe(27), error=True)
        self.assertEqual(self.listing(), [])
        self.call({"action": "logout"}, 403, admin=True)
        self.call(
            {
                "action": "rotate",
                "current": self.password,
                "password": "short",
                "csrf": self.csrf,
            },
            422,
            admin=True,
        )
        new_secret = secrets.token_urlsafe(27)
        self.call(
            {
                "action": "rotate",
                "current": self.password,
                "password": new_secret,
                "csrf": self.csrf,
            },
            admin=True,
        )
        # Keep the old browser cookie to test server-side invalidation.
        self.call({"action": "list"}, 401, admin=True)
        self.call({"action": "login", "password": self.password}, 401)
        self.password = new_secret
        self.login(setup=False)
        self.call({"action": "logout", "csrf": self.csrf}, admin=True)
        self.call({"action": "list"}, 401, admin=True)
        self.login(setup=False)
        self.cli("reset", secrets.token_urlsafe(27))
        self.call({"action": "list"}, 401, admin=True)

    def test_preflight_rate_limit_and_known_aliases(self):
        examples = [
            "https://doi.org/10.1234/FIRST",
            "doi:10.1234/first",
            "PMID:12345678",
            "https://pubmed.ncbi.nlm.nih.gov/12345678/",
            "https://europepmc.org/article/MED/12345678",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC1234/",
            "pmc1234",
            "https://www.example.org/studies/first/?utm_source=tracking#note",
        ]
        for source in examples:
            with self.subTest(source=source):
                result = self.check(source)
                self.assertTrue(result["duplicate"])
                self.assertEqual(result["paper"]["id"], INDEXED["id"])
                self.assertNotIn("token", result)
        for _ in range(35 - len(examples)):
            self.assertFalse(self.check(SUBMITTED["source"])["duplicate"])
        self.check(SUBMITTED["source"], 429)
        self.assertEqual(self.call()["papers"], [INDEXED])
        self.assertIsNone(self.cli("claim"))
        with closing(sqlite3.connect(self.db)) as db:
            self.assertFalse(
                any(
                    "127.0.0.1" in row[0]
                    for row in db.execute("SELECT actor FROM rates")
                )
            )

    def test_origin_honeypot_and_invalid_links(self):
        payload = {
            "action": "check",
            "source": SUBMITTED["source"],
            "nonce": self.nonce,
        }
        self.call(method="DELETE", code=405)
        self.call(payload, 403, headers={"Origin": ""})
        self.call(payload, 403, headers={"Origin": "https://example.org"})
        self.call(payload, 403, headers={"Sec-Fetch-Site": "cross-site"})
        self.call(payload, 415, headers={"Content-Type": "text/plain"})
        self.call(payload | {"website": "filled"}, 400)
        self.call(payload | {"state": "assessed"}, 400)
        self.call(payload | {"title": "x" * 33000}, 413)
        self.call(payload | {"nonce": "bad"}, 403)
        for source in [
            "http://example.org/paper",
            "https://user:token@example.org/paper",
            "https://example.org/",
            "https://example.org/paper?access_token=secret",
            "https://127.0.0.1/test",
            "https://example.local/paper",
            "NCT123",
            "unverified text",
        ]:
            with self.subTest(source=source):
                self.check(source, 422)
        self.assertEqual(self.call()["papers"], [INDEXED])

    def test_submission_spam_and_conflict_between_check_and_insert(self):
        form = self.form()
        self.call(form, 429)
        self.wait_for_form()
        self.call(form | {"token": ""}, 403)
        self.call(form | {"source": "PMID:98765"}, 403)
        self.call(form | {"nonce": self.call()["nonce"]}, 429)
        self.call(form | {"consent": False}, 422)
        self.call(form | {"title": "<b>Markup</b>"}, 422)
        self.call(form | {"reason": "Visit https://example.org"}, 422)
        self.call(form | {"reason": "Mail contact@example.org"}, 422)
        self.call(form | {"report": "unknown"}, 422)
        collision = self.call(form | {"title": INDEXED["title"].upper() + "!"}, 409)
        self.assertEqual(collision["paper"]["id"], INDEXED["id"])
        self.assertEqual(self.call(form, 201), {"ok": True})
        self.assertIsNone(self.call(form, 409)["paper"])
        self.assertIsNone(
            self.call(
                self.form(source="PMID:98765", title=SUBMITTED["title"].lower()), 409
            )["paper"]
        )
        self.call(self.form(source="PMID:88888", title="Different study"), 429)
        self.assertEqual(
            self.check("https://doi.org/10.9876/second"),
            {"duplicate": True, "paper": None},
        )
        self.assertIsNone(self.cli("claim"))
        self.login()
        self.assertEqual(len(self.listing()), 1)

    def test_processing_publication_and_private_history(self):
        form = self.form()
        self.login()
        self.wait_for_form()
        self.call(form, 201)
        (first,) = self.listing()
        self.assertEqual(first["state"], "pending")
        self.assertFalse(first["public"])
        self.assertEqual(first["reason"], SUBMITTED["reason"])
        self.assertEqual(first["identifier"], "10.9876/second")
        self.assertEqual(self.call(admin=True)["papers"], [INDEXED])
        self.call({"action": "queue", "id": first["id"]}, 401)
        self.decide(first, "queue", 403, csrf="invalid")
        self.decide(first, "queue", 422, targets=[])
        self.decide(first, "queue", 422, reports=["unknown"])
        self.decide(first, "assess", 409, confirm=True)
        self.decide(first, "save")
        self.decide(first, "queue", 409)
        (saved,) = self.listing()
        self.decide(saved, "queue", targets=["conclusions", "dashboards"])
        claimed = self.cli("claim")
        self.assertIsNone(self.cli("claim"))
        self.assertNotIn("notes", claimed["job"])
        self.assertEqual(claimed["job"]["reports"], [REPORT])
        self.assertEqual(claimed["job"]["targets"], ["conclusions", "dashboards"])
        (running,) = self.listing()
        self.assertEqual(running["state"], "running")
        self.decide(running, "save", 409)
        self.assertFalse(self.finish(claimed | {"lease": "wrong"})["ok"])
        self.assertTrue(self.finish(claimed)["ok"])
        self.assertFalse(self.finish(claimed)["ok"])
        (item,) = self.listing()
        self.assertEqual(item["state"], "review")
        self.assertIn(ANALYSIS["summary"], item["result"])
        self.assertEqual(item["coverage"], "abstract")
        self.assertEqual(item["notes"], NOTE)
        self.assertEqual(self.call()["papers"], [INDEXED])
        self.assertEqual(self.check("PMC4567"), {"duplicate": True, "paper": None})
        self.decide(item, "assess", 422)
        self.decide(item, "assess", 422, confirm=True, notes="")
        self.decide(item, "assess", confirm=True)
        public = self.call()
        self.assert_private(public)
        new = [p for p in public["papers"] if p["id"] == first["id"]]
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0]["stage"], "Assessed")
        self.assertEqual(new[0]["reports"], [REPORT])
        duplicate = self.check("PMID:87654321")
        self.assert_private(duplicate)
        self.assertEqual(duplicate["paper"], new[0])
        (published,) = self.listing()
        self.assertEqual(published["state"], "assessed")
        self.assertTrue(published["public"])
        self.assertGreaterEqual(len(published["history"]), 6)
        self.decide(published, "save", 409, title="Changed title without approval")
        self.decide(published, "archive")
        self.assertEqual(self.call()["papers"], [INDEXED])
        (archived,) = self.listing()
        self.decide(archived, "restore")
        self.assertEqual(self.listing()[0]["state"], "pending")
        self.assertEqual(self.call()["papers"], [INDEXED])

    def test_worker_resolves_alias_conflict_and_corrected_citation(self):
        form = self.form()
        self.login()
        self.wait_for_form()
        self.call(form, 201)
        (item,) = self.listing()
        self.decide(item, "queue")
        claim = self.cli("claim")
        result = ANALYSIS | {"identifiers": ["PMC4567", INDEXED["doi"]]}
        self.assertTrue(self.finish(claim, result)["ok"])
        (review,) = self.listing()
        self.assertTrue(review["conflict"])
        self.assertTrue(self.check("PMC4567")["duplicate"])
        self.decide(review, "assess", 409, confirm=True)
        self.assertEqual(self.call()["papers"], [INDEXED])
        self.decide(review, "save", 409, source=INDEXED["url"])
        self.decide(review, "save", source="PMID:87654321")
        (corrected,) = self.listing()
        self.assertEqual(corrected["state"], "pending")
        self.assertFalse(corrected["conflict"])
        self.assertFalse(corrected["result"])
        self.assertFalse(self.check(SUBMITTED["source"])["duplicate"])
        self.assertFalse(self.check("PMC4567")["duplicate"])
        self.assertTrue(self.check("PMID:87654321")["duplicate"])
        self.decide(corrected, "assess", 409, confirm=True)
        self.assertEqual(self.call()["papers"], [INDEXED])

    def test_worker_expiry_retry_cancel_and_late_results(self):
        form = self.form()
        self.login()
        self.wait_for_form()
        self.call(form, 201)
        (first,) = self.listing()
        self.decide(first, "queue")
        original = self.cli("claim")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE jobs SET until_at=0")
        self.assertFalse(self.finish(original)["ok"])
        retry = self.cli("claim")
        self.assertNotEqual(original["lease"], retry["lease"])
        self.assertFalse(self.finish(original)["ok"])
        self.assertTrue(
            self.finish(retry, {"status": "failed", "summary": "Provider unavailable"})[
                "ok"
            ]
        )
        (failed,) = self.listing()
        self.assertEqual(failed["state"], "failed")
        self.decide(failed, "queue")
        active = self.cli("claim")
        (running,) = self.listing()
        self.decide(running, "cancel")
        self.assertFalse(self.finish(active)["ok"])
        (pending,) = self.listing()
        self.assertEqual(pending["state"], "pending")
        self.assertIsNone(self.cli("claim"))
        self.assertEqual(self.call()["papers"], [INDEXED])

    def test_private_storage_permissions(self):
        self.assertEqual(self.store.stat().st_mode & 0o077, 0)
        self.assertEqual(self.db.stat().st_mode & 0o077, 0)
        self.db.chmod(0o644)
        self.call(code=503)
        self.db.chmod(0o600)
        self.store.chmod(0o755)
        self.call(code=503)


if __name__ == "__main__":
    unittest.main()
