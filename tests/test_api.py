import csv, json, sys, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
sys.path.insert(0, str(Path(__file__).parent.parent))
from app import Store, make_handler

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Store(out=self.tmp.name)))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.tmp.cleanup()

    def call(self, method, path, body=None, actor=None):
        headers = {"X-Reviewer-Role": actor} if actor else {}
        data = None if body is None else json.dumps(body).encode()
        url = f"http://127.0.0.1:{self.server.server_port}{path}"
        try:
            with urlopen(Request(url, data, headers, method=method)) as r:
                return r.status, json.loads(r.read())
        except HTTPError as e:
            return e.code, json.loads(e.read())

    def test_normal_filter_counts(self):
        for status, n in (("pending", 10), ("open", 9), ("closed", 5)):
            code, rows = self.call("GET", "/api/applications?status=" + status)
            self.assertEqual((code, len(rows)), (200, n))

    def test_normal_recruiter_update(self):
        code, row = self.call("PATCH", "/api/applications/APPLICATION-0001/status", {"status": "open"}, "recruiter")
        self.assertEqual((code, row["status"]), (200, "open"))
        with open(Path(self.tmp.name) / "working-data.csv", newline="") as f:
            saved = list(csv.DictReader(f))
        self.assertEqual(saved[0]["status"], "open")

    def test_missing_field(self):
        code, d = self.call("POST", "/api/applications", {"application_id": "APPLICATION-0025"})
        self.assertEqual(code, 400); self.assertIn("missing", d["error"])

    def test_empty_body(self):
        self.assertEqual(self.call("POST", "/api/applications")[0], 400)

    def test_viewer_forbidden(self):
        self.assertEqual(self.call("PATCH", "/api/applications/APPLICATION-0001/status", {"status": "open"}, "viewer")[0], 403)

    def test_closed_cannot_reopen(self):
        self.assertEqual(self.call("PATCH", "/api/applications/APPLICATION-0004/status", {"status": "open"}, "recruiter")[0], 409)

    def test_duplicate_id(self):
        row = dict(application_id="APPLICATION-0001", role="owner", status="pending", submitted_date="x", reviewer_role="viewer")
        self.assertEqual(self.call("POST", "/api/applications", row)[0], 409)

    def test_bad_filter_and_unknown_id(self):
        self.assertEqual(self.call("GET", "/api/applications?status=bad")[0], 422)
        self.assertEqual(self.call("GET", "/api/applications/NOPE")[0], 404)

if __name__ == "__main__":
    unittest.main(verbosity=2)
