"""Content-addressed evidence and a local, append-only case review history."""

import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .diagnosis import investigate
from .evidence import build_view, normalize

MAX_BYTES = 4 * 1024 * 1024
EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
STARTERS = ("order-mismatch.json", "clean-run.json", "incomplete-handoff.json")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def acquired_at():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class IntegrityError(Exception):
    """Saved bytes differ from their acquisition fingerprint."""


class ReviewConflict(Exception):
    """The analyst and the server are viewing different results."""


def investigation(normalized, profile, opaque_service=None, method="constraints", **options):
    view = build_view(normalized, profile, opaque_service)
    result = investigate(view, method=method, **options)
    # Bind decisions to the actual substantive output independently of call timing.
    identity = {key: result.get(key) for key in (
        "method", "status", "findings", "alternatives", "missing_evidence", "abstain_from", "checks"
    )}
    analysis_id = digest(encoded([__version__, view["view_hash"], identity]))
    return {"version": __version__, "view": view, "diagnosis": result,
            "analysis_id": analysis_id, "reviews": []}


class CaseStore:
    def __init__(self, directory):
        self.root = Path(directory)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.raw_dir = self.root / "raw"
        self.raw_dir.mkdir(mode=0o700, exist_ok=True)
        self.db_path = self.root / "cases.sqlite3"
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS cases (
                    case_id TEXT PRIMARY KEY, source_hash TEXT NOT NULL, format TEXT NOT NULL,
                    title TEXT NOT NULL, run_id TEXT NOT NULL, acquired TEXT NOT NULL,
                    starter INTEGER NOT NULL, byte_count INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS reviews (
                    id INTEGER PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(case_id),
                    analysis_id TEXT NOT NULL, decision TEXT NOT NULL, note TEXT NOT NULL,
                    author TEXT NOT NULL, created TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS review_scope ON reviews(case_id, analysis_id, id);
            """)
        self.db_path.chmod(0o600)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("PRAGMA foreign_keys=ON")
                yield db
        finally:
            db.close()

    def seed(self):
        for name in STARTERS:
            self.import_bytes((EXAMPLES / name).read_bytes(), starter=True)

    def _preserve(self, data, sha):
        target = self.raw_dir / sha
        if not target.exists():
            with tempfile.NamedTemporaryFile(dir=self.raw_dir, delete=False) as temp:
                try:
                    temp.write(data)
                    temp.flush()
                    os.fsync(temp.fileno())
                    temp.close()
                    os.chmod(temp.name, 0o400)
                    try:
                        os.link(temp.name, target)
                    except FileExistsError:
                        pass  # A concurrent import won the same content-addressed slot.
                finally:
                    os.unlink(temp.name)
        if digest(target.read_bytes()) != sha:
            raise IntegrityError("Stored evidence failed its SHA-256 check.")

    def import_bytes(self, data, format="auto", starter=False):
        if not 0 < len(data) <= MAX_BYTES:
            raise ValueError("Supply a non-empty evidence file of at most 4 MiB.")
        normalized = normalize(data, format=format)
        sha = digest(data)
        self._preserve(data, sha)
        case_id = digest(encoded([sha, normalized["adapter"]]))
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO cases VALUES (?,?,?,?,?,?,?,?)",
                       (case_id, sha, format, normalized["title"], normalized["run_id"],
                        acquired_at(), int(starter), len(data)))
        return case_id

    def list_cases(self):
        with self.connection() as db:
            rows = db.execute("""SELECT case_id,title,run_id,acquired,starter,byte_count
                                 FROM cases ORDER BY starter ASC,
                                 CASE WHEN starter=0 THEN acquired END DESC, rowid ASC""")
            return [dict(row) for row in rows]

    def load(self, case_id):
        with self.connection() as db:
            case = db.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()
        if case is None:
            raise KeyError("Unknown case.")
        try:
            raw = (self.raw_dir / case["source_hash"]).read_bytes()
        except FileNotFoundError as exc:
            raise IntegrityError("The acquired evidence file is missing.") from exc
        if digest(raw) != case["source_hash"]:
            raise IntegrityError("Stored evidence failed its SHA-256 check.")
        return normalize(raw, format=case["format"])

    def report(self, case_id, profile="P0", opaque_service=None):
        package = investigation(self.load(case_id), profile, opaque_service)
        with self.connection() as db:
            rows = db.execute("""SELECT id,decision,note,author,created FROM reviews
                                 WHERE case_id=? AND analysis_id=? ORDER BY id""",
                              (case_id, package["analysis_id"]))
            package["reviews"] = [dict(row) for row in rows]
        return package

    def intake(self, case_id):
        record = self.load(case_id)
        return {"adapter": record["adapter"], "source_hash": record["source_hash"],
                "normalized_hash": record["normalized_hash"], "diagnostics": record["diagnostics"],
                "services": sorted({e["service"] for e in record["events"] if e.get("service")})}

    def review(self, case_id, profile, opaque_service, payload):
        result = self.report(case_id, profile, opaque_service)
        if payload.get("analysis_id") != result["analysis_id"]:
            raise ReviewConflict("The evidence view or diagnosis changed. Reopen it before saving.")
        decision = payload.get("decision")
        if decision not in ("accept", "amend", "dispute", "note"):
            raise ValueError("Select a review decision.")
        note, author = payload.get("note", ""), payload.get("author", "")
        if not isinstance(note, str) or len(note) > 8000:
            raise ValueError("Review notes must be text of at most 8,000 characters.")
        if decision != "accept" and not note.strip():
            raise ValueError("Add a note explaining the review.")
        if not isinstance(author, str) or len(author) > 100:
            raise ValueError("Reviewer name must be text of at most 100 characters.")
        with self.connection() as db:
            cursor = db.execute("""INSERT INTO reviews (case_id,analysis_id,decision,note,author,created)
                                    VALUES (?,?,?,?,?,?)""", (case_id, result["analysis_id"],
                                decision, note.strip(), author.strip(), acquired_at()))
            return cursor.lastrowid
