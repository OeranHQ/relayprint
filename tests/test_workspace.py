"""Exercise the same acquisition, review and export paths as the local workbench."""

import hashlib
import http.client
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path

from forensics.__main__ import main
from forensics.server import make_server
from forensics.store import CaseStore, EXAMPLES, IntegrityError, ReviewConflict


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = CaseStore(self.temp.name)
        self.raw = (EXAMPLES / "order-mismatch.json").read_bytes()

    def test_concurrent_import_preserves_exactly_one_case_and_original_bytes(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            receipts = list(pool.map(self.store.import_bytes, [self.raw] * 12))
        self.assertEqual(len(set(receipts)), 1)
        self.assertEqual(len(self.store.list_cases()), 1)
        path = self.store.raw_dir / hashlib.sha256(self.raw).hexdigest()
        self.assertEqual(path.read_bytes(), self.raw)
        self.assertFalse(path.stat().st_mode & 0o222)
        path.chmod(0o600)
        path.write_bytes(b"altered")
        with self.assertRaises(IntegrityError):
            self.store.report(receipts[0])
        with self.assertRaises(IntegrityError):
            self.store.import_bytes(self.raw)

    def test_review_is_preserved_and_scoped_to_diagnosis(self):
        case = self.store.import_bytes(self.raw)
        report = self.store.report(case)
        self.store.review(case, "P0", None, {"decision": "amend", "note": "Request the receipt.",
                          "analysis_id": report["analysis_id"], "author": "Analyst"})
        self.store.review(case, "P0", None, {"decision": "accept", "analysis_id": report["analysis_id"]})
        reopened = CaseStore(self.temp.name)
        self.assertEqual([r["decision"] for r in reopened.report(case)["reviews"]], ["amend", "accept"])
        self.assertEqual(reopened.report(case, "P1")["reviews"], [])
        self.assertEqual(reopened.report(case, "P0", "order_lookup")["reviews"], [])
        with self.assertRaises(ReviewConflict):
            self.store.review(case, "P1", None, {"decision": "accept", "analysis_id": report["analysis_id"]})
        with self.assertRaises(ValueError):
            self.store.review(case, "P0", None, {"decision": "dispute", "analysis_id": report["analysis_id"]})

    def test_cli_report_and_trusted_source_locator(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(main(["investigate", str(EXAMPLES / "order-mismatch.json"), "--profile", "P1", "--output-format", "json"]), 0)
        report = json.loads(out.getvalue())
        event = report["view"]["events"][-1]
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(main(["locate", str(EXAMPLES / "order-mismatch.json"), event["id"], "--profile", "P1"]), 0)
        self.assertEqual(json.loads(out.getvalue())["source_ref"], "#/events/5")
        with redirect_stderr(StringIO()):
            self.assertEqual(main(["locate", str(EXAMPLES / "order-mismatch.json"), "e3", "--profile", "P1"]), 1)


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = make_server(cls.temp.name, 0, demo=True)
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join()
        cls.temp.cleanup()

    def request(self, path, method="GET", body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def test_browser_endpoints_and_profile_scoped_report(self):
        status, _, raw = self.request("/api/cases")
        self.assertEqual(status, 200)
        library = json.loads(raw)
        case = library["cases"][0]["case_id"]
        base = "/api/cases/" + case
        _, _, raw = self.request(base + "/workspace?profile=P0")
        package = json.loads(raw)
        headers = {"X-Workspace-Token": library["token"], "Content-Type": "application/json"}
        post = json.dumps({"analysis_id": package["analysis_id"], "decision": "note", "note": "private-review-marker"})
        self.assertEqual(self.request(base + "/reviews", "POST", post, headers)[0], 201)
        self.assertEqual(self.request(base + "/reviews?profile=P1", "POST", post, headers)[0], 409)
        for fmt in ("json", "txt"):
            code, hdr, content = self.request(base + "/report?profile=P1&format=" + fmt)
            self.assertEqual(code, 200)
            self.assertIn("attachment", hdr["Content-Disposition"])
            self.assertNotIn(b"private-review-marker", content)
            self.assertNotIn(b"ORD-2047", content)
        self.assertIn(b"private-review-marker", self.request(base + "/report?format=txt")[2])
        self.assertIn(b"normalized_hash", self.request(base + "/intake")[2])
        self.assertEqual(self.request(base + "/workspace?profile=BAD")[0], 400)
        self.assertEqual(self.request(base + "/workspace?opaque=missing")[0], 400)

    def test_upload_errors_and_browser_request_boundary(self):
        _, _, raw = self.request("/api/cases")
        token = json.loads(raw)["token"]
        content = {"Content-Type": "application/octet-stream"}
        self.assertEqual(self.request("/api/cases", "POST", b"bad", content)[0], 403)
        content["X-Workspace-Token"] = token
        self.assertEqual(self.request("/api/cases", "POST", b"bad", content)[0], 400)
        content["Origin"] = "https://elsewhere.invalid"
        self.assertEqual(self.request("/api/cases", "POST", b"bad", content)[0], 403)
        self.assertEqual(self.request("/api/cases", headers={"Host": "elsewhere.invalid"})[0], 403)
        self.assertEqual(self.request("/.forensics/raw/abc")[0], 404)
        code, hdr, _ = self.request("/")
        self.assertEqual(code, 200)
        self.assertIn("frame-ancestors 'none'", hdr["Content-Security-Policy"])

    def test_who_when_import_and_gold_isolation(self):
        obj = {"question": "Find the parcel.", "question_ID": 910, "ground_truth": "SECRET-LABEL",
               "history": [{"role": "assistant", "name": "Planner", "content": "I have a lead."}]}
        token = json.loads(self.request("/api/cases")[2])["token"]
        hdr = {"X-Workspace-Token": token, "Content-Type": "application/octet-stream"}
        status, _, raw = self.request("/api/cases", "POST", json.dumps(obj), hdr)
        self.assertEqual(status, 201)
        case = json.loads(raw)["case_id"]
        code, _, raw = self.request("/api/cases/" + case + "/report?format=json")
        self.assertEqual(code, 200)
        self.assertNotIn(b"SECRET-LABEL", raw)
        self.assertEqual(json.loads(raw)["view"]["events"][0]["source_ref"], "#/history/0")
