"""Recruiter dashboard + application API (simulated project, Python standard library only)."""
import csv, json, os, threading
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).parent
FIELDS = ["application_id", "role", "status", "submitted_date", "reviewer_role"]
ROLES = {"owner", "agent", "requester"}
STATUSES = ["pending", "open", "closed"]
REVIEWER_ROLES = {"recruiter", "viewer"}
TRANSITIONS = {"pending": ["open", "closed"], "open": ["closed"], "closed": []}

class ApiError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message

def validate(row):
    if not isinstance(row, dict):
        raise ApiError(400, "body must be a JSON object")
    unknown = sorted(set(row) - set(FIELDS))
    if unknown:
        raise ApiError(400, "unknown field(s): " + ", ".join(unknown))
    missing = [f for f in FIELDS if not isinstance(row.get(f), str) or not row[f].strip()]
    if missing:
        raise ApiError(400, "missing or empty field(s): " + ", ".join(missing))
    for field, allowed in (("role", ROLES), ("status", STATUSES), ("reviewer_role", REVIEWER_ROLES)):
        if row[field] not in allowed:
            raise ApiError(422, f"invalid {field}: {row[field]}")

class Store:
    """Reads the original CSV (never modified) and saves changes to a working copy."""
    def __init__(self, source=ROOT / "data/practice-data.csv", out=ROOT / "output"):
        self.out = Path(out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.work = self.out / "working-data.csv"
        self.audit = self.out / "audit-log.jsonl"
        self.lock = threading.Lock()
        with open(self.work if self.work.exists() else source, newline="", encoding="utf-8") as f:
            self.rows = list(csv.DictReader(f))
        for row in self.rows:
            validate(row)

    def _save(self, action, app_id, before, after):
        with open(self.work, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, FIELDS)
            w.writeheader()
            w.writerows(self.rows)
        entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "action": action, "application_id": app_id, "from": before, "to": after}
        with open(self.audit, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def list(self, filters):
        for key, value in filters.items():
            if key not in ("status", "role", "reviewer_role", "q"):
                raise ApiError(400, f"unknown filter: {key}")
            allowed = {"status": STATUSES, "role": ROLES, "reviewer_role": REVIEWER_ROLES}.get(key)
            if allowed and value and value not in allowed:
                raise ApiError(422, f"invalid {key}: {value}")
        q = filters.get("q", "").lower()
        return [r for r in self.rows
                if q in r["application_id"].lower()
                and all(not v or r[k] == v for k, v in filters.items() if k != "q")]

    def get(self, app_id):
        for r in self.rows:
            if r["application_id"] == app_id:
                return r
        raise ApiError(404, "application not found")

    def create(self, row):
        validate(row)
        if row["status"] != "pending":
            raise ApiError(422, "new applications must start as pending")
        with self.lock:
            if any(r["application_id"] == row["application_id"] for r in self.rows):
                raise ApiError(409, "application_id already exists")
            self.rows.append({f: row[f] for f in FIELDS})
            self._save("create", row["application_id"], None, "pending")
            return self.rows[-1]

    def set_status(self, app_id, body, actor):
        if actor != "recruiter":
            raise ApiError(403, "only a recruiter can change status")
        if not isinstance(body, dict) or set(body) != {"status"} or not body["status"]:
            raise ApiError(400, "body must be exactly {\"status\": \"...\"}")
        new = body["status"]
        if new not in STATUSES:
            raise ApiError(422, f"invalid status: {new}")
        with self.lock:
            row = self.get(app_id)
            old = row["status"]
            if new not in TRANSITIONS[old]:
                raise ApiError(409, f"cannot change status from {old} to {new}")
            row["status"] = new
            self._save("status", app_id, old, new)
            return row

    def stats(self):
        return {"total": len(self.rows),
                **{s: sum(r["status"] == s for r in self.rows) for s in STATUSES}}

def make_handler(store):
    class Handler(BaseHTTPRequestHandler):
        def send(self, code, data, ctype="application/json"):
            body = data if isinstance(data, bytes) else json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def body(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= 10_000:
                    raise ApiError(400, "request body is empty or too large")
                return json.loads(self.rfile.read(length))
            except ValueError:
                raise ApiError(400, "invalid JSON")

        def route(self, method):
            url = urlparse(self.path)
            parts = url.path.strip("/").split("/")
            try:
                if method == "GET" and url.path == "/":
                    return self.send(200, (ROOT / "static/index.html").read_bytes(), "text/html; charset=utf-8")
                if method == "GET" and parts == ["api", "stats"]:
                    return self.send(200, store.stats())
                if parts == ["api", "applications"]:
                    if method == "GET":
                        q = {k: v[0] for k, v in parse_qs(url.query).items()}
                        return self.send(200, store.list(q))
                    if method == "POST":
                        return self.send(201, store.create(self.body()))
                if len(parts) == 3 and parts[:2] == ["api", "applications"] and method == "GET":
                    return self.send(200, store.get(parts[2]))
                if len(parts) == 4 and parts[:2] == ["api", "applications"] and parts[3] == "status" and method == "PATCH":
                    return self.send(200, store.set_status(parts[2], self.body(), self.headers.get("X-Reviewer-Role")))
                raise ApiError(404, "route not found")
            except ApiError as e:
                self.send(e.code, {"error": e.message})

        def do_GET(self): self.route("GET")
        def do_POST(self): self.route("POST")
        def do_PATCH(self): self.route("PATCH")
        def log_message(self, *args): pass
    return Handler

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"Open http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), make_handler(Store())).serve_forever()
