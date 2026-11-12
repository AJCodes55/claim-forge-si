"""Intake and Phase 2B evidence persistence. Phase 3 adds leases, reservations and migrations."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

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
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
