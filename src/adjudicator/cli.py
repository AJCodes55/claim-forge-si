"""Local investigation, private state inspection, explicit human review and evidence export."""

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
from adjudicator.contracts.schemas import ClaimInput, PolicyChunk, ReviewAction, PolicyDeclarations, ResumeRequest
from adjudicator.ingestion.errors import IntakeError
from adjudicator.ingestion.intake import load_case, submit_claim
from adjudicator.llm.client import FakeModelClient, ModelReply, OpenAICompatibleClient
from adjudicator.retrieval.policy import load_policy
from adjudicator.settings import ConfigError, Settings
from adjudicator.storage.db import connect
from adjudicator.storage.exports import export_evidence
from adjudicator.tools.arithmetic import check_invoice
from adjudicator.tools.weather import fetch_wind
from adjudicator.workflows.investigation import investigate_case, review_case
from adjudicator.workflows.recovery import recover_case
from adjudicator.workflows.resume import resume_case
from adjudicator.storage.continuations import load_continuation
from adjudicator.storage.execution import execution_status

FAKE_REPLY = '{"proposed_outcome": "READY_FOR_REVIEW", "findings": [], "unresolved_issues": []}'


def _live_client(s: Settings) -> OpenAICompatibleClient:
    s.require_live_model()
    return OpenAICompatibleClient(s.course_llm_base_url, s.course_llm_api_key.get_secret_value(), s.course_llm_model,
                                  reasoning_effort=s.course_llm_reasoning_effort)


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
    b = sub.add_parser("baseline", aliases=["investigate"], help="investigate a claim; default ONE_PASS_BASELINE")
    b.add_argument("claim", type=Path)
    b.add_argument("--mode", choices=[m.value for m in WorkflowMode], default=WorkflowMode.ONE_PASS_BASELINE.value)
    b.add_argument("--weather-mode", choices=[m.value for m in ProvenanceMode], default=None)
    b.add_argument("--chunks", type=Path, help="explicit fixture override: JSON list of PolicyChunk; default retrieves the pinned policy")
    b.add_argument("--fake-model", action="store_true", help="offline canned reply; output is labeled fake-model")
    b.add_argument("--declarations", type=Path, help="PolicyDeclarations JSON saved with the claim (policy period, deductible)")
    t = sub.add_parser("export-trace", help="emit a code-only sanitized trace for one case/run")
    t.add_argument("--case-id", required=True)
    t.add_argument("--run-id", required=True)
    e = sub.add_parser("export-evidence", help="emit a masked shared view of one stored case/run")
    e.add_argument("--case-id", required=True)
    e.add_argument("--run-id", required=True)
    r = sub.add_parser("review", help="apply an explicit local human ReviewAction JSON")
    r.add_argument("action", type=Path)
    c = sub.add_parser("case-state", help="inspect the private persisted execution state")
    c.add_argument("--case-id", required=True)
    x = sub.add_parser("execution-state", help="inspect durable limits, reservations and call status (no raw replies)")
    x.add_argument("--case-id", required=True)
    x.add_argument("--run-id", required=True)
    x = sub.add_parser("recover", help="recover an expired/failed execution to human review without repeating I/O")
    x.add_argument("--case-id", required=True)
    x.add_argument("--run-id", required=True)
    x.add_argument("--expected-version", type=int, required=True)
    x.add_argument("--action-id", required=True)
    x = sub.add_parser("continuation-state", help="inspect a saved human evidence request and child lineage")
    x.add_argument("--case-id", required=True)
    x.add_argument("--review-action-id", required=True)
    x = sub.add_parser("resume", help="execute one saved human request within its original remaining limits")
    x.add_argument("request", type=Path, help="ResumeRequest JSON; no budgets, coordinates or tool arguments")
    x.add_argument("--fake-model", action="store_true")
    x.add_argument("--weather-mode", choices=[m.value for m in ProvenanceMode], default='REPLAYED')
    x.add_argument("--no-policy-index", action="store_true", help="saved-context-only fixture path; no fresh policy retrieval/support")
    server = sub.add_parser("serve", help="start the trusted local API (no UI yet)")
    server.add_argument("--host", choices=['127.0.0.1', 'localhost', '::1'], default='127.0.0.1')
    server.add_argument("--port", type=int, default=8000)
    server.add_argument("--offline", action="store_true", help="server-selected fake model and replayed weather")
    args = p.parse_args(argv)
    s = Settings()

    try:
        if args.cmd == "serve":
            from adjudicator.api.app import create_app
            import uvicorn
            if not 1 <= args.port <= 65535:
                raise ValueError('port must be between 1 and 65535')
            if args.offline:
                s = s.model_copy(update={'app_profile': 'test', 'weather_mode': ProvenanceMode.REPLAYED})
            # HTTP client logs can contain street-address queries.
            from logging import WARNING, getLogger
            for logger_name in ('httpx', 'httpcore'):
                getLogger(logger_name).setLevel(WARNING)
            # One process owns each DB. No reload/multiprocess workers and no
            # access logging of URLs/query strings containing private identifiers.
            uvicorn.run(create_app(s), host=args.host, port=args.port, workers=1,
                        access_log=False, log_level='warning')
            return 0
        if args.cmd == "arithmetic":
            claim = ClaimInput.model_validate_json(args.claim.read_text())
            out = check_invoice(claim.invoice).model_dump(mode="json") if claim.invoice else {"error": "invoice not confirmed"}
        elif args.cmd == "weather-check":
            out = fetch_wind(args.lat, args.lon, datetime.fromisoformat(args.time), args.tz,
                             mode=ProvenanceMode(args.mode) if args.mode else s.weather_mode).model_dump(mode="json")
        elif args.cmd == "export-trace":
            from adjudicator.storage.traces import export_trace
            with closing(connect(s.sqlite_path)) as conn:
                out = export_trace(conn, case_id=args.case_id, run_id=args.run_id)
        elif args.cmd == "export-evidence":
            with closing(connect(s.sqlite_path)) as conn:
                out = export_evidence(conn, case_id=args.case_id, run_id=args.run_id)
        elif args.cmd == "continuation-state":
            with closing(connect(s.sqlite_path)) as conn:
                saved = load_continuation(conn, case_id=args.case_id, review_action_id=args.review_action_id)
                out = saved.model_dump(mode='json', exclude={'approved_budget', 'review_hash', 'resume_hash'})
        elif args.cmd == "resume":
            request = ResumeRequest.model_validate_json(args.request.read_text(encoding="utf-8"))
            index = None if args.no_policy_index else load_policy(s.policy_manifest_path)
            def resumed_client():
                return (FakeModelClient([ModelReply(ok=True, model_id='fake-model', content=FAKE_REPLY,
                        usage={'total_tokens': 0})]) if args.fake_model else _live_client(s))
            with closing(connect(s.sqlite_path)) as conn:
                out = resume_case(conn, request, client_factory=resumed_client, index=index,
                                  weather_mode=ProvenanceMode(args.weather_mode)).model_dump(mode='json')
        elif args.cmd == "execution-state":
            with closing(connect(s.sqlite_path)) as conn:
                out = execution_status(conn, case_id=args.case_id, run_id=args.run_id)
        elif args.cmd == "recover":
            with closing(connect(s.sqlite_path)) as conn:
                out = recover_case(conn, case_id=args.case_id, run_id=args.run_id,
                    expected_case_version=args.expected_version, recovery_id=args.action_id).model_dump(mode="json")
        elif args.cmd == "case-state":
            with closing(connect(s.sqlite_path)) as conn:
                out = load_case(conn, args.case_id).model_dump(mode="json")
        elif args.cmd == "review":
            action = ReviewAction.model_validate_json(args.action.read_text())
            with closing(connect(s.sqlite_path)) as conn:
                out = review_case(conn, action).model_dump(mode="json")
        elif args.cmd == "model-check":
            r = _live_client(s).complete('Reply with exactly {"ok": true}', "ping", max_output_tokens=1000, deadline_s=60)
            out = {"ok": r.ok, "model_id": r.model_id, "content": r.content, "usage": r.usage,
                   "error_kind": r.error_kind, "error": r.error, "latency_ms": r.latency_ms}
        else:
            claim = ClaimInput.model_validate_json(args.claim.read_text())
            chunks = TypeAdapter(list[PolicyChunk]).validate_json(args.chunks.read_text()) if args.chunks else None
            index = None if args.chunks else load_policy(s.policy_manifest_path)
            run_id = f"run-{uuid.uuid4().hex[:12]}"
            with closing(connect(s.sqlite_path)) as conn:
                decl = PolicyDeclarations.model_validate_json(args.declarations.read_text()) if args.declarations else None
                case = submit_claim(conn, s.upload_root, claim, decl)
                def client_factory():
                    return (FakeModelClient([ModelReply(ok=True, model_id="fake-model", content=FAKE_REPLY, usage={"total_tokens": 0})])
                            if args.fake_model else _live_client(s))
                result = investigate_case(conn, case_id=case.case_id, run_id=run_id,
                    expected_case_version=case.version, client_factory=client_factory, index=index, chunks=chunks,
                    max_active_seconds=s.max_active_seconds, max_tokens=s.max_tokens,
                    max_replans=s.max_replans, max_tool_attempts=s.max_tool_attempts, workflow_mode=WorkflowMode(args.mode),
                    weather_mode=ProvenanceMode(args.weather_mode) if args.weather_mode else s.weather_mode)
            out = result.model_dump(mode="json")
            path = Path("var/runs") / f"{run_id}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(out, indent=1))
            print(f"saved {path}", file=sys.stderr)
    except IntakeError as e:
        print(f"case error: {e}", file=sys.stderr)
        return 2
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
