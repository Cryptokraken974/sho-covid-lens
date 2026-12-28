"""Black-box checks with a temporary loopback PHP server. No third-party requests."""

import concurrent.futures
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
ITEM = dict(
    finding="audit-1",
    type="method",
    evidence="https://example.org/study#table1",
    argument="The reported count differs from the original table.",
    correction="Please recheck the count against table one.",
    website="",
)


class Service(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.root = root
        web = root / "public"
        self.path = web / "covid19"
        self.path.mkdir(parents=True)
        self.store = root / "covid19-review"
        self.db = self.store / "challenges.sqlite"
        shutil.copy(HERE / "challenges.php", self.path)
        shutil.copy(HERE / "moderate.php", root)
        (self.path / "findings.json").write_text(json.dumps(["audit-1", "audit-2"]))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        host = f"127.0.0.1:{self.port}"
        self.origin = "http://" + host
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("CVL_")}
        self.server = subprocess.Popen(
            ["php", "-S", host, "-t", str(web)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=root,
            env=self.env,
        )
        self.addCleanup(self.close_server)
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=1):
                    return
            except OSError:
                time.sleep(0.02)
        self.fail("Server failed to start")

    def close_server(self):
        self.server.terminate()
        self.server.wait(timeout=4)

    def call(self, data=None, code=200, query="", headers=None, method=None):
        h = {"Content-Type": "application/json", "Origin": self.origin}
        h.update(headers or {})
        body = json.dumps(data).encode() if data is not None else None
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=4)
        try:
            conn.request(
                method or ("GET" if data is None else "POST"),
                "/covid19/challenges.php" + query,
                body,
                h,
            )
            r = conn.getresponse()
            raw = r.read()
            self.assertEqual(r.getheader("Cache-Control"), "no-store")
            self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))
            self.assertIsNone(r.getheader("Set-Cookie"))
            self.assertNotIn(str(self.root).encode(), raw)
            self.assertIn(r.status, code if isinstance(code, tuple) else (code,), raw)
            result = json.loads(raw)
            if r.status > 399:
                self.assertEqual(list(result), ["error"])
            return result
        finally:
            conn.close()

    def cli(self, *args, data=None, error=False):
        result = subprocess.run(
            ["php", "moderate.php", *args],
            cwd=self.root,
            env=self.env
            | {
                "CVL_API": str(self.path / "challenges.php"),
                "CVL_REVIEW_DIR": str(self.store),
            },
            input=json.dumps(data).encode() if data is not None else b"",
            capture_output=True,
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_receipt_moderation_and_takedown(self):
        self.assertEqual(self.call(), {"items": []})
        created = self.call(ITEM, 201)
        receipt = created["id"]
        self.assertRegex(receipt, r"^[a-f0-9]{32}$")
        self.assertEqual(self.call(ITEM), created)
        status = "?id=" + receipt
        self.assertEqual(self.call(query=status)["status"], "pending")
        self.assertNotIn("argument", self.call(query=status))
        self.assertEqual(self.call(query="?finding=audit-1")["items"], [])
        self.assertEqual(self.call()["items"], [])
        self.assertEqual(len(self.cli("list")), 1)
        review = self.cli("show", receipt)
        key = review["reviewKey"]
        self.assertEqual(review["record"]["argument"], ITEM["argument"])
        reply = {
            "response": "A reviewer has checked this evidence link.",
            "argument": "Edited text with the correct details.",
        }
        self.cli("publish", receipt, "", data=reply, error=True)
        self.cli("publish", receipt, key, data=reply | {"argument": "<b>invalid</b>"}, error=True)
        self.assertEqual(self.call()["items"], [])
        self.cli("publish", receipt, key, data=reply)
        self.assertEqual(self.cli("list"), [])
        self.assertEqual(len(self.cli("list", "all")), 1)
        self.assertEqual(self.call(query="?finding=audit-2")["items"], [])
        public = self.call(query="?finding=audit-1")["items"][0]
        self.assertEqual(self.call()["items"], [public])
        self.assertEqual(public["argument"], reply["argument"])
        self.assertEqual(public["evidence"], ITEM["evidence"])
        self.assertNotIn("digest", public)
        self.assertNotIn("reviewKey", public)
        self.assertEqual(self.call(query=status)["response"], reply["response"])
        self.cli("decline", receipt, key, data=reply, error=True)
        for i, (action, state) in enumerate(
            [("uphold", "upheld"), ("unresolved", "unresolved"),
             ("correct", "corrected"), ("decline", "declined")], start=1
        ):
            current = self.cli("show", receipt)
            self.assertEqual(len(current["history"]), i)
            self.cli(action, receipt, current["reviewKey"], data={"response": "An editorial update."})
            self.assertEqual(self.call(query=status)["status"], state)
        self.assertEqual(self.call()["items"], [])
        self.assertEqual(self.cli("show", receipt)["record"]["argument"], "")
        self.assertNotIn("argument", self.call(query=status))
        self.assertEqual(self.call(ITEM)["status"], "declined")

    def test_boundaries(self):
        self.call(query="?finding=unknown", code=404)
        self.call(query="?finding[]=audit-1", code=422)
        self.call(query="?id=0", code=404)
        self.call(query="?id=" + "a" * 32, code=404)
        self.call(query="?all=1", code=400)
        self.call(query="?finding=audit-1&id=no", code=400)
        self.call(method="DELETE", code=405)
        self.call(ITEM, 403, headers={"Origin": ""})
        self.call(ITEM, 403, headers={"Origin": "https://example.org"})
        self.call(ITEM, 403, headers={"Sec-Fetch-Site": "cross-site"})
        self.call(ITEM, 415, headers={"Content-Type": "text/plain"})
        self.call(ITEM | {"website": "spam"}, 400)
        self.call(ITEM | {"contact": "spam"}, 400)
        self.call(ITEM | {"finding": "audit-9"}, 404)
        self.call(ITEM | {"argument": "a" * 35000}, 413)
        for field in [
            {"type": "x"}, {"type": 1}, {"argument": ""},
            {"argument": "Do not send <script>alert('x')</script>"},
            {"argument": "a" * 3001}, {"argument": "Please write to abc@example.org"},
            {"correction": "a" * 1501}, {"correction": ["a" * 11]},
            {"correction": "Hidden control \u202e characters"},
        ]:
            self.call(ITEM | field, 422)
        for address in [
            "http://example.org", "https://user@example.org", "https://192.168.1.1",
            "https://127.0.0.1", "https://[::1]", "https://example.local",
            "javascript:alert(1)", "data:text/html,test", "https://test.internal",
            "https://example.org:9000", "https://example.org/?token=test",
            "https://example.org/" + "a" * 2048,
        ]:
            self.call(ITEM | {"evidence": address}, 422)
        self.assertEqual(self.cli("list", "all"), [])
        self.call(ITEM | {"argument": "理由を記入します。" * 5}, 201)
        self.assertEqual(self.store.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.db.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(b"127.0.0.1", self.db.read_bytes())
        self.assertFalse(list(self.path.glob("*.sqlite*")))

    def test_rate_and_retries(self):
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            receipts = list(pool.map(lambda _: self.call(ITEM, (200, 201)), range(8)))
        self.assertEqual(len({r["id"] for r in receipts}), 1)
        for n in range(4):
            self.call(ITEM | {"correction": ITEM["correction"] + str(n)}, 201)
        self.call(ITEM | {"finding": "audit-2"}, 429)
        self.assertEqual(self.call(ITEM), receipts[0])
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE rates SET received=0")
        self.call(ITEM | {"finding": "audit-2"}, 201)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM rates").fetchone()[0], 1)

    def test_storage_fails_closed(self):
        self.store.symlink_to(self.path, target_is_directory=True)
        self.call(ITEM, 503)
        self.assertFalse(self.db.exists())
        self.store.unlink()
        self.store.mkdir()
        self.store.chmod(0o755)
        self.call(ITEM, 503)
        self.assertFalse(self.db.exists())


if __name__ == "__main__":
    unittest.main()
