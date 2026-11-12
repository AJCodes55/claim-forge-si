"""Phase 1 commands: arithmetic, weather-check, model-check, baseline."""

import argparse
import json
import sqlite3
import sys
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path

from pydantic import TypeAdapter

from adjudicator.contracts.enums import ProvenanceMode, WorkflowMode
from adjudicator.contracts.schemas import ClaimInput, PolicyChunk
from adjudicator.llm.client import FakeModelClient, ModelReply, OpenAICompatibleClient
from adjudicator.retrieval.policy import load_policy
from adjudicator.retrieval.questions import retrieve_questions
from adjudicator.settings import ConfigError, Settings
from adjudicator.storage.db import connect
from adjudicator.storage.checks import initialize_checks
from adjudicator.storage.exports import export_evidence
from adjudicator.storage.ledger import create_run, save_result
from adjudicator.tools.arithmetic import check_invoice
from adjudicator.tools.weather import fetch_wind
from adjudicator.workflows.baseline import build_packet, run_mode
from adjudicator.verification.service import validate_policy_result

FAKE_REPLY = '{"proposed_outcome": "READY_FOR_REVIEW", "findings": [], "unresolved_issues": []}'


def _live_client(s: Settings) -> OpenAICompatibleClient:
    s.require_live_model()
    return OpenAICompatibleClient(s.course_llm_base_url, s.course_llm_api_key.get_secret_value(), s.course_llm_model)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="adjudicator")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("arithmetic", help="check a claim's invoice arithmetic")
    a.add_argument("claim", type=Path)
    w = sub.add_parser("weather-check", help="query the weather adapter")
    w.add_argument("--lat", type=float, required=True)
    w.add_argument("--lon", type=float, required=True)
    w.add_argument("--time", required=True, help="ISO-8601 with offset, e.g. 2024-05-28T17:00:00-05:00")
    w.add_argument("--tz", required=True, help="IANA timezone, e.g. America/Chicago")
    w.add_argument("--mode", choices=[m.value for m in ProvenanceMode], default=None)
    sub.add_parser("model-check", help="one minimal call to the course model")
    b = sub.add_parser("baseline", help="run ONE_PASS_BASELINE on a claim")
    b.add_argument("claim", type=Path)
    b.add_argument("--chunks", type=Path, help="explicit fixture override: JSON list of PolicyChunk; default retrieves the pinned policy")
    b.add_argument("--fake-model", action="store_true", help="offline canned reply; output is labeled fake-model")
    e = sub.add_parser("export-evidence", help="emit a masked shared view of one stored case/run")
    e.add_argument("--case-id", required=True)
    e.add_argument("--run-id", required=True)
    args = p.parse_args(argv)
    s = Settings()

    try:
        if args.cmd == "arithmetic":
            claim = ClaimInput.model_validate_json(args.claim.read_text())
            out = check_invoice(claim.invoice).model_dump(mode="json") if claim.invoice else {"error": "invoice not confirmed"}
        elif args.cmd == "weather-check":
            out = fetch_wind(args.lat, args.lon, datetime.fromisoformat(args.time), args.tz,
                             mode=ProvenanceMode(args.mode) if args.mode else s.weather_mode).model_dump(mode="json")
        elif args.cmd == "export-evidence":
            with closing(connect(s.sqlite_path)) as conn:
                out = export_evidence(conn, case_id=args.case_id, run_id=args.run_id)
        elif args.cmd == "model-check":
            r = _live_client(s).complete('Reply with exactly {"ok": true}', "ping", max_output_tokens=1000, deadline_s=60)
            out = {"ok": r.ok, "model_id": r.model_id, "content": r.content, "usage": r.usage,
                   "error_kind": r.error_kind, "error": r.error, "latency_ms": r.latency_ms}
        else:
            claim = ClaimInput.model_validate_json(args.claim.read_text())
            index = None
            if args.chunks:
                chunks = TypeAdapter(list[PolicyChunk]).validate_json(args.chunks.read_text())
                provenance = {"method": "explicit supplied chunks; source not verified"}
            else:
                index = load_policy(s.policy_manifest_path)
                retrieval = retrieve_questions(index, policy_id=claim.policy_id, policy_version=claim.policy_version,
                                               sanitized_claim={"narrative": claim.narrative})
                chunks = retrieval.chunks
                provenance = {**index.provenance, "queries": [q.query for q in retrieval.questions],
                              "chunk_ids": [c.chunk_id for c in chunks],
                              "selections": [q.model_dump(mode="json") for q in retrieval.questions]}
            run_id = f"run-{uuid.uuid4().hex[:12]}"
            packet = build_packet(claim, chunks, policy_provenance=provenance)
            # Save source evidence before dispatch; a model failure must not erase completed preparation.
            with closing(connect(s.sqlite_path)) as conn:
                create_run(conn, packet, case_id=claim.case_id, run_id=run_id)
                initialize_checks(conn, case_id=claim.case_id, run_id=run_id)
                client = FakeModelClient([ModelReply(ok=True, model_id="fake-model", content=FAKE_REPLY)]) if args.fake_model else _live_client(s)
                result = run_mode(WorkflowMode.ONE_PASS_BASELINE, packet, client,
                                  case_id=claim.case_id, run_id=run_id,
                                  max_active_seconds=s.max_active_seconds, max_tokens=s.max_tokens)
                result, _ = validate_policy_result(conn, result, index)
                save_result(conn, result)
            out = result.model_dump(mode="json")
            path = Path("var/runs") / f"{run_id}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(out, indent=1))
            print(f"saved {path}", file=sys.stderr)
    except ConfigError as e:
        print(f"config error: {e}", file=sys.stderr)
        return 2
    except sqlite3.Error:
        print("database could not save or load this run; check the configured SQLite path and permissions", file=sys.stderr)
        return 2
    except OSError:
        print("input or policy file could not be read or result could not be saved; check configured paths and permissions", file=sys.stderr)
        return 2
    except ValueError as e:  # includes pydantic ValidationError
        print(f"invalid input: {e}", file=sys.stderr)
        return 2
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
