"""Intake and Phase 2B evidence persistence. Phase 3 adds leases, reservations and migrations."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
import uuid

from adjudicator.storage.execution import CONTINUATION_MIGRATION, MIGRATION
from adjudicator.storage.traces import MIGRATION as TRACE_MIGRATION
from adjudicator.storage.api_jobs import MIGRATION as API_MIGRATION

SCHEMA = """
CREATE TABLE IF NOT EXISTS artifacts (
  artifact_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, sha256 TEXT NOT NULL,
  size_bytes INTEGER NOT NULL, page_count INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cases (
  case_id TEXT PRIMARY KEY, version INTEGER NOT NULL, claim_json TEXT NOT NULL, state_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invoice_drafts (
  case_id TEXT NOT NULL REFERENCES cases(case_id), draft_version INTEGER NOT NULL,
  artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id), draft_json TEXT NOT NULL,
  PRIMARY KEY (case_id, draft_version));
CREATE TABLE IF NOT EXISTS confirmed_invoices (
  case_id TEXT NOT NULL REFERENCES cases(case_id), invoice_version INTEGER NOT NULL,
  invoice_json TEXT NOT NULL, source TEXT NOT NULL, artifact_id TEXT, draft_version INTEGER,
  discrepancy_note TEXT, action_id TEXT, created_at TEXT NOT NULL,
  PRIMARY KEY (case_id, invoice_version));
CREATE TABLE IF NOT EXISTS actions (
  case_id TEXT NOT NULL, action_id TEXT NOT NULL, request_hash TEXT NOT NULL, response_json TEXT NOT NULL,
  PRIMARY KEY (case_id, action_id));
CREATE TABLE IF NOT EXISTS evidence_runs (
  run_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, source_case_id TEXT NOT NULL,
  packet_hash TEXT NOT NULL, workflow_mode TEXT NOT NULL, packet_json TEXT NOT NULL,
  result_json TEXT, UNIQUE (case_id, run_id));
CREATE TABLE IF NOT EXISTS evidence_ledger (
  case_id TEXT NOT NULL, run_id TEXT NOT NULL, evidence_id TEXT NOT NULL, entry_json TEXT NOT NULL,
  PRIMARY KEY (case_id, run_id, evidence_id),
  FOREIGN KEY (case_id, run_id) REFERENCES evidence_runs(case_id, run_id));
CREATE TABLE IF NOT EXISTS required_checks (
  case_id TEXT NOT NULL, run_id TEXT NOT NULL, name TEXT NOT NULL,
  revision INTEGER NOT NULL CHECK (revision >= 1), attempt_id TEXT, record_json TEXT NOT NULL,
  PRIMARY KEY (case_id, run_id, name, revision),
  UNIQUE (case_id, run_id, name, attempt_id),
  FOREIGN KEY (case_id, run_id) REFERENCES evidence_runs(case_id, run_id));
CREATE TABLE IF NOT EXISTS finding_assessments (
  case_id TEXT NOT NULL, run_id TEXT NOT NULL, verification_id TEXT NOT NULL,
  finding_key TEXT NOT NULL, assessment_json TEXT NOT NULL,
  PRIMARY KEY (case_id, run_id, verification_id),
  FOREIGN KEY (case_id, run_id) REFERENCES evidence_runs(case_id, run_id));
CREATE TABLE IF NOT EXISTS workflow_decisions (
  case_id TEXT NOT NULL, run_id TEXT NOT NULL, decision_id TEXT NOT NULL, decision_json TEXT NOT NULL,
  PRIMARY KEY (case_id, run_id, decision_id),
  FOREIGN KEY (case_id, run_id) REFERENCES evidence_runs(case_id, run_id));
CREATE TABLE IF NOT EXISTS declarations (
  case_id TEXT PRIMARY KEY REFERENCES cases(case_id), declarations_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS finding_assessments_by_assertion
  ON finding_assessments(case_id, run_id, finding_key);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)  # transactions are explicit
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1, 2, 3, 4):
            raise ValueError("database schema is newer or incompatible; use a compatible application")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = FULL")
        conn.execute("PRAGMA busy_timeout = 5000")
        # Additive v0/v1/v2/v3 -> v4 migration: existing evidence/cases are never rewritten.
        # DDL and its version stamp commit together, and rerunning connect is safe.
        conn.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + MIGRATION + CONTINUATION_MIGRATION + TRACE_MIGRATION + API_MIGRATION + "PRAGMA user_version = 4; COMMIT;")
    except BaseException:
        if conn.in_transaction:
            conn.rollback()
        conn.close()
        raise
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection):
    # Public storage helpers may compose under a single atomic workflow commit.
    # Inner failures roll back to a savepoint, never commit the outer transaction.
    nested = conn.in_transaction
    name = 'sp_' + uuid.uuid4().hex
    conn.execute(f"SAVEPOINT {name}" if nested else "BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute(f"RELEASE SAVEPOINT {name}" if nested else "COMMIT")
    except BaseException:
        if conn.in_transaction:
            if nested:
                conn.execute(f"ROLLBACK TO SAVEPOINT {name}")
                conn.execute(f"RELEASE SAVEPOINT {name}")
            else:
                conn.execute("ROLLBACK")
        raise
