"""Append-only local corpus. Every revision references immutable original responses."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import sqlite3

from .transport import store_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS objects (
    hash TEXT PRIMARY KEY NOT NULL, payload BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS versions (
    key TEXT NOT NULL, revision INTEGER NOT NULL, fingerprint TEXT NOT NULL,
    captured TEXT NOT NULL, summary TEXT NOT NULL, record TEXT NOT NULL,
    PRIMARY KEY (key, revision)
);
CREATE TABLE IF NOT EXISTS assets (
    key TEXT NOT NULL, revision INTEGER NOT NULL, kind TEXT NOT NULL,
    url TEXT NOT NULL, hash TEXT NOT NULL REFERENCES objects,
    PRIMARY KEY(key,revision,kind), FOREIGN KEY(key,revision) REFERENCES versions
);
CREATE TABLE IF NOT EXISTS observations (
    key TEXT NOT NULL, revision INTEGER NOT NULL, checked TEXT NOT NULL,
    FOREIGN KEY(key,revision) REFERENCES versions
);
CREATE TABLE IF NOT EXISTS numerical_runs (
    uid TEXT PRIMARY KEY NOT NULL, key TEXT NOT NULL, revision INTEGER NOT NULL,
    created TEXT NOT NULL, summary TEXT NOT NULL, report TEXT NOT NULL,
    FOREIGN KEY(key,revision) REFERENCES versions
);
CREATE TABLE IF NOT EXISTS study_plans (
    key TEXT NOT NULL, revision INTEGER NOT NULL, filename TEXT NOT NULL,
    hash TEXT NOT NULL REFERENCES objects, captured TEXT NOT NULL,
    pages TEXT NOT NULL, text_hash TEXT NOT NULL, extractor TEXT NOT NULL,
    PRIMARY KEY (key,revision,filename), FOREIGN KEY(key,revision) REFERENCES versions
);
CREATE TABLE IF NOT EXISTS protocol_reviews (
    uid TEXT PRIMARY KEY NOT NULL, pmid TEXT NOT NULL, article INTEGER NOT NULL,
    nct TEXT NOT NULL, registry INTEGER NOT NULL, saved TEXT NOT NULL, report TEXT NOT NULL,
    FOREIGN KEY(pmid,article) REFERENCES versions, FOREIGN KEY(nct,registry) REFERENCES versions
);
CREATE TABLE IF NOT EXISTS integrity_runs (
    uid TEXT PRIMARY KEY NOT NULL, comparison TEXT NOT NULL REFERENCES protocol_reviews,
    created TEXT NOT NULL, report TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS integrity_history ON integrity_runs(comparison,created DESC);
CREATE TABLE IF NOT EXISTS integrity_decisions (
    id INTEGER PRIMARY KEY, uid TEXT NOT NULL REFERENCES integrity_runs,
    code TEXT NOT NULL, decision TEXT NOT NULL, reviewer TEXT NOT NULL,
    rationale TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS integrity_notes ON integrity_decisions(uid,code,id);
CREATE TABLE IF NOT EXISTS forensic_media (
    key TEXT NOT NULL, revision INTEGER NOT NULL, filename TEXT NOT NULL, url TEXT NOT NULL,
    hash TEXT NOT NULL REFERENCES objects, captured TEXT NOT NULL,
    PRIMARY KEY (key,revision,filename), FOREIGN KEY(key,revision) REFERENCES versions
);
CREATE TABLE IF NOT EXISTS forensic_runs (
    uid TEXT PRIMARY KEY NOT NULL, basis TEXT NOT NULL, created TEXT NOT NULL, report TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS forensic_history ON forensic_runs(basis,created DESC);
CREATE TABLE IF NOT EXISTS forensic_decisions (
    id INTEGER PRIMARY KEY, uid TEXT NOT NULL REFERENCES forensic_runs,
    finding TEXT NOT NULL, decision TEXT NOT NULL CHECK(decision IN ('confirm','dismiss','defer')),
    reviewer TEXT NOT NULL, rationale TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS forensic_notes ON forensic_decisions(uid,finding,id);
CREATE TABLE IF NOT EXISTS timeline_statements (
    id TEXT PRIMARY KEY NOT NULL, created TEXT NOT NULL, record TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS timeline_dates (
    claim TEXT NOT NULL, source TEXT NOT NULL, created TEXT NOT NULL, fingerprint TEXT NOT NULL,
    record TEXT NOT NULL, PRIMARY KEY (claim, source)
);
CREATE TABLE IF NOT EXISTS timeline_snapshots (
    uid TEXT PRIMARY KEY NOT NULL, claim TEXT NOT NULL, as_of TEXT NOT NULL,
    saved TEXT NOT NULL, report TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS timeline_history ON timeline_snapshots(claim,as_of DESC,saved DESC);
CREATE TABLE IF NOT EXISTS timeline_appraisals (
    id INTEGER PRIMARY KEY, uid TEXT NOT NULL REFERENCES timeline_snapshots,
    statement TEXT NOT NULL, created TEXT NOT NULL, record TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS timeline_judgments ON timeline_appraisals(uid,statement,id);
CREATE TABLE IF NOT EXISTS synthesis_questions (
    claim TEXT PRIMARY KEY NOT NULL, created TEXT NOT NULL, fingerprint TEXT NOT NULL, dataset TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS syntheses (
    uid TEXT PRIMARY KEY NOT NULL, claim TEXT NOT NULL, saved TEXT NOT NULL, report TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS by_question ON syntheses(claim,saved DESC);
CREATE TABLE IF NOT EXISTS synthesis_ratings (
    id INTEGER PRIMARY KEY, uid TEXT NOT NULL REFERENCES syntheses,
    reviewer TEXT NOT NULL, rationale TEXT NOT NULL, level TEXT NOT NULL,
    domains TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS rating_lookup ON synthesis_ratings(uid,id);
CREATE INDEX IF NOT EXISTS paired_reviews ON protocol_reviews(pmid,nct,saved DESC);
CREATE TABLE IF NOT EXISTS protocol_decisions (
    id INTEGER PRIMARY KEY, uid TEXT NOT NULL REFERENCES protocol_reviews,
    position INTEGER NOT NULL, decision TEXT NOT NULL, reviewer TEXT NOT NULL,
    rationale TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS decision_lookup ON protocol_decisions(uid,position,id);
CREATE INDEX IF NOT EXISTS numerical_versions ON numerical_runs(key,revision,created DESC,uid DESC);
CREATE INDEX IF NOT EXISTS observed ON observations(key,revision,checked);
"""


def encode(value):
    return json.dumps(
        value, allow_nan=False, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )


@contextmanager
def connection():
    directory = store_dir()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory / "corpus.sqlite", timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA recursive_triggers = ON")
        db.executescript(SCHEMA)
        for table in (
            "objects",
            "versions",
            "assets",
            "observations",
            "numerical_runs",
            "study_plans",
            "protocol_reviews",
            "protocol_decisions",
            "integrity_runs",
            "integrity_decisions",
            "forensic_media",
            "forensic_runs",
            "forensic_decisions",
            "timeline_statements",
            "timeline_dates",
            "timeline_snapshots",
            "timeline_appraisals",
            "synthesis_questions",
            "syntheses",
            "synthesis_ratings",
        ):
            for action in ("UPDATE", "DELETE"):
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS protect_{table}_{action}
                    BEFORE {action} ON {table} BEGIN
                    SELECT RAISE(ABORT, 'immutable corpus record'); END""")
        with db:
            yield db


def _history(db, key):
    rows = db.execute(
        """SELECT revision, captured, fingerprint, summary,
        (SELECT MAX(checked) FROM observations o WHERE o.key=v.key AND o.revision=v.revision) checked
        FROM versions v WHERE key=? ORDER BY revision DESC""",
        (key,),
    )
    return [
        dict(
            json.loads(row["summary"]),
            revision=row["revision"],
            captured=row["captured"],
            fingerprint=row["fingerprint"],
            checked=row["checked"],
        )
        for row in rows
    ]


def _detail(db, key, revision=None):
    history = _history(db, key)
    if not history:
        raise ValueError("No saved source with this ID.")
    revision = history[0]["revision"] if revision is None else revision
    match = next((h for h in history if h["revision"] == revision), None)
    if match is None:
        raise ValueError("Unknown version for this source.")
    data = db.execute(
        "SELECT record FROM versions WHERE key=? AND revision=?", (key, revision)
    ).fetchone()
    assets = [
        dict(row)
        for row in db.execute(
            """SELECT kind,url,a.hash,length(payload) AS bytes
        FROM assets a JOIN objects o ON a.hash=o.hash WHERE key=? AND revision=? ORDER BY kind""",
            (key, revision),
        )
    ]
    return {**json.loads(data["record"]), **match, "history": history, "assets": assets}


def detail(key, revision=None):
    with connection() as db:
        return _detail(db, key, revision)


def listing():
    # Keep extracted bodies and raw files off the queue's request path.
    with connection() as db:
        return current_sources(db)


def current_sources(db):
    """Read latest summaries in the caller's transaction."""
    rows = db.execute("""SELECT summary, v.revision, captured, fingerprint,
      (SELECT MAX(checked) FROM observations o WHERE o.key=v.key AND o.revision=v.revision) checked
      FROM versions v JOIN (SELECT key, MAX(revision) AS latest FROM versions GROUP BY key) x
      ON v.key=x.key AND v.revision=x.latest ORDER BY captured DESC, v.key""")
    return [
        dict(
            json.loads(r["summary"]),
            revision=r["revision"],
            captured=r["captured"],
            checked=r["checked"],
            fingerprint=r["fingerprint"],
        )
        for r in rows
    ]


def raw_object(key, revision, kind):
    with connection() as db:
        row = db.execute(
            """SELECT a.hash,payload FROM assets a JOIN objects o ON a.hash=o.hash
            WHERE key=? AND revision=? AND kind=?""",
            (key, revision, kind),
        ).fetchone()
        if not row:
            raise ValueError("Source file unavailable.")
        if sha256(row["payload"]).hexdigest() != row["hash"]:
            raise ValueError("Integrity check failed. The saved source has changed.")
        return row["payload"]


def save(record, files):
    """Deduplicate consecutive identical content, including across provider response timestamps."""
    key = record["id"]
    summary = {
        k: record[k]
        for k in (
            "id",
            "title",
            "authors",
            "venue",
            "published",
            "doi",
            "pmcid",
            "url",
            "status",
            "coverage",
        )
    }
    summary.update(section_count=len(record["sections"]), table_count=len(record["tables"]))
    # Fingerprint source content rather than our display text. A volatile OAI wrapper is not a paper change.
    fingerprints = {}
    assets = []
    for kind, (url, body) in files.items():
        digest = sha256(body).hexdigest()
        assets.append((kind, url, digest, body))
        if kind == "article":
            start, end = body.find(b"<article"), body.rfind(b"</article>")
            stable = body[start : end + 10] if 0 <= start < end else body
        elif kind == "registry":
            stable = encode(json.loads(body)).encode()
        else:
            stable = body
        fingerprints[kind] = sha256(stable).hexdigest()
    fingerprint = sha256(encode(fingerprints).encode()).hexdigest()
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        last = db.execute(
            """SELECT revision,fingerprint,summary FROM versions WHERE key=?
                          ORDER BY revision DESC LIMIT 1""",
            (key,),
        ).fetchone()
        changed = not last or last["fingerprint"] != fingerprint
        if (
            last
            and json.loads(last["summary"])["coverage"] == "full_text"
            and record["coverage"] != "full_text"
        ):
            previous = db.execute(
                "SELECT hash FROM assets WHERE key=? AND revision=? AND kind='citation'",
                (key, last["revision"]),
            ).fetchone()
            if previous["hash"] == fingerprints["citation"]:
                raise ValueError(
                    "Full text could not be refreshed. The previous version is unchanged. "
                    + " ".join(record["warnings"])[:300]
                )
            # A correction or retraction may be indexed even when the previous article is unavailable.
            record = dict(
                record,
                warnings=[
                    "The PubMed citation changed. Earlier full text is available in History.",
                    *record["warnings"],
                ],
            )
        revision = (last["revision"] if last else 0) + int(changed)
        if changed:
            db.execute(
                "INSERT INTO versions VALUES (?,?,?,?,?,?)",
                (key, revision, fingerprint, now, encode(summary), encode(record)),
            )
            for kind, url, digest, body in assets:
                db.execute("INSERT OR IGNORE INTO objects VALUES (?,?)", (digest, body))
                db.execute(
                    "INSERT INTO assets VALUES (?,?,?,?,?)", (key, revision, kind, url, digest)
                )
        db.execute("INSERT INTO observations VALUES (?,?,?)", (key, revision, now))
        return {"changed": changed, "item": _detail(db, key, revision)}
