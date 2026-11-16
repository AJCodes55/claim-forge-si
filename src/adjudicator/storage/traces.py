"""Code-only immutable event payloads; private routing stays outside shared traces."""
import hashlib
import hmac
import json
import re
from contextlib import contextmanager

from adjudicator.contracts.schemas import EvidenceMaskingMetadata, SharedTraceExport, TraceEvent
from adjudicator.ingestion.errors import Conflict

MAX_EVENTS = 4096
MIGRATION = """
CREATE TABLE IF NOT EXISTS run_traces (
 case_id TEXT NOT NULL, run_id TEXT NOT NULL, sequence INTEGER NOT NULL,
 event_json TEXT NOT NULL, previous_digest TEXT NOT NULL, digest TEXT NOT NULL,
 PRIMARY KEY(case_id,run_id,sequence),
 FOREIGN KEY(case_id,run_id) REFERENCES evidence_runs(case_id,run_id));
CREATE TABLE IF NOT EXISTS run_trace_heads (
 case_id TEXT NOT NULL, run_id TEXT NOT NULL, sequence INTEGER NOT NULL, digest TEXT NOT NULL,
 PRIMARY KEY(case_id,run_id),
 FOREIGN KEY(case_id,run_id) REFERENCES evidence_runs(case_id,run_id));
"""


def _context(conn, case_id, run_id):
    from adjudicator.storage.ledger import load_packet, LedgerError
    try:
        packet = load_packet(conn, case_id=case_id, run_id=run_id)
    except LedgerError:
        raise Conflict('trace run is unavailable or incompatible') from None
    configs = [a.provenance['masking'] for a in packet.tool_attempts if 'masking' in a.provenance]
    try:
        if len(configs) != 1:
            raise ValueError('configuration')
        key = bytes.fromhex(EvidenceMaskingMetadata.model_validate(configs[0]).key)
    except (ValueError, TypeError):
        raise Conflict('trace privacy configuration is incompatible or corrupt') from None
    mode = conn.execute('SELECT workflow_mode FROM evidence_runs WHERE case_id=? AND run_id=?',
                        (case_id, run_id)).fetchone()[0]
    return packet, key, mode


def opaque_ref(key, kind, value):
    if kind not in {'case','run','call','attempt','evidence','action','model'} or not isinstance(value, str):
        raise Conflict('invalid trace reference')
    return kind + '_' + hmac.new(key, (kind + '\0' + value).encode(), hashlib.sha256).hexdigest()[:24]


def _digest(key, case_id, run_id, previous, encoded):
    body = json.dumps([case_id,run_id,previous,encoded], separators=(',',':')).encode()
    return hmac.new(key, body, hashlib.sha256).hexdigest()


def _validated_row(row,key,case_id,run_id,mode):
    seq,encoded,prev,digest=row
    if (type(seq) is not int or seq<1 or not isinstance(encoded,str)
            or any(not isinstance(value,str) or re.fullmatch(r'[a-f0-9]{64}',value) is None for value in (prev,digest))):
        raise Conflict('trace row encoding or integrity metadata is corrupt')
    try:
        item=TraceEvent.model_validate_json(encoded)
    except ValueError:
        raise Conflict('trace event is incompatible or corrupt') from None
    if ((item.sequence,item.case_ref,item.run_ref,item.workflow_mode.value)!=(seq,opaque_ref(key,'case',case_id),opaque_ref(key,'run',run_id),mode)
            or not hmac.compare_digest(_digest(key,case_id,run_id,prev,encoded),digest)):
        raise Conflict('trace scope or integrity is corrupt')
    return item


def append_trace(conn, case_id, run_id, kind, at, *, refs=None, **fields):
    """Internal transaction participant. Callers own the lifecycle/fenced write.

    Only typed code values enter payloads; arbitrary strings/arguments are never
    projected through a heuristic sanitizer. Opaque IDs are stable within a root
    packet key and cannot expose user-chosen names inside IDs.
    """
    if not conn.in_transaction:
        raise Conflict('trace writes require the caller transaction')
    _, key, mode = _context(conn, case_id, run_id)
    for name,value in (refs or {}).items():
        label = {'action_ref':'action','parent_run_ref':'run','call_ref':'call','origin_run_ref':'run',
                 'attempt_ref':'attempt','model_ref':'model','evidence_refs':'evidence'}[name]
        fields[name] = [opaque_ref(key,label,v) for v in value] if name=='evidence_refs' else (
            opaque_ref(key,label,value) if value is not None else None)
    from adjudicator.storage.execution import load_execution
    exists=conn.execute('SELECT 1 FROM run_execution WHERE case_id=? AND run_id=?',(case_id,run_id)).fetchone()
    record=load_execution(conn,case_id=case_id,run_id=run_id) if exists else None
    native=record is not None and record.trace_version=='trace-event-v1'
    last=conn.execute('SELECT sequence,event_json,previous_digest,digest FROM run_traces WHERE case_id=? AND run_id=? ORDER BY sequence DESC LIMIT 1',
                      (case_id,run_id)).fetchone()
    head=conn.execute('SELECT sequence,digest FROM run_trace_heads WHERE case_id=? AND run_id=?',(case_id,run_id)).fetchone()
    if last:
        _validated_row(last,key,case_id,run_id,mode)
    expected_head=(last[0],last[3]) if last else None
    if head!=expected_head:
        raise Conflict('trace head and event tail disagree')
    if last is not None:
        root=conn.execute('SELECT sequence,event_json,previous_digest,digest FROM run_traces WHERE case_id=? AND run_id=? AND sequence=1',(case_id,run_id)).fetchone()
        if root is not None:
            original=_validated_row(root,key,case_id,run_id,mode)
            if original.kind=='RUN_STARTED' and original.limits is not None and not native:
                raise Conflict('native trace marker or execution journal is missing')
    # Native history cannot silently restart after deletion. Authenticate its
    # original limits and current tail before any owning action can extend it.
    if native:
        if last is None:
            if kind!='RUN_STARTED' or record.status!='ACTIVE':
                raise Conflict('native trace history is missing')
        else:
            first=conn.execute('SELECT sequence,event_json,previous_digest,digest FROM run_traces WHERE case_id=? AND run_id=? AND sequence=1',(case_id,run_id)).fetchone()
            if first is None:
                raise Conflict('native trace start is missing')
            start=_validated_row(first,key,case_id,run_id,mode)
            if start.kind!='RUN_STARTED' or first[2]!='0'*64 or start.limits!=record.budget.limits:
                raise Conflict('native trace start or original limits disagree')
    if kind=='RUN_STARTED' and last is not None:
        raise Conflict('trace run start already exists')
    seq,previous=(last[0]+1,last[3]) if last else (1,'0'*64)
    if seq > MAX_EVENTS:
        raise Conflict('trace event allowance exceeded; manual handling required')
    event = TraceEvent(sequence=seq,case_ref=opaque_ref(key,'case',case_id),run_ref=opaque_ref(key,'run',run_id),
                       workflow_mode=mode,kind=kind,at=at,**fields)
    encoded = event.model_dump_json()
    conn.execute('INSERT INTO run_traces VALUES (?,?,?,?,?,?)',
        (case_id,run_id,seq,encoded,previous,_digest(key,case_id,run_id,previous,encoded)))
    conn.execute('INSERT INTO run_trace_heads VALUES (?,?,?,?) ON CONFLICT(case_id,run_id) DO UPDATE SET sequence=excluded.sequence,digest=excluded.digest',
                 (case_id,run_id,seq,_digest(key,case_id,run_id,previous,encoded)))
    return event


def managed_trace(conn, case_id, run_id, kind, *, refs=None, **fields):
    # Standalone fixture engines have no durable journal. Do not fabricate a
    # complete trace for them; they export explicitly as PARTIAL_LEGACY.
    from adjudicator.storage.execution import assert_execution_write, load_execution, now
    if not conn.execute('SELECT 1 FROM run_execution WHERE case_id=? AND run_id=?',(case_id,run_id)).fetchone():
        return
    assert_execution_write(conn,case_id,run_id)
    record=load_execution(conn,case_id=case_id,run_id=run_id)
    append_trace(conn,case_id,run_id,kind,now(),refs=refs,counters=record.budget.counters,
        stop_reason=record.budget.stop_reason,fence=record.fence,**fields)


def execution_trace(conn, record, kind, at):
    from adjudicator.storage.execution import list_calls
    mapped={'ACQUIRED':'RUN_STARTED','RESERVED':'CALL_RESERVED','REVIEW':'REVIEW_READY'}
    if kind=='HEARTBEAT': return
    refs={}
    fields={'counters':record.budget.counters,'stop_reason':record.budget.stop_reason,
            'fence':record.fence,'case_version':record.case_version}
    if kind=='ACQUIRED':
        from adjudicator.storage.continuations import continuation_for_run
        parent=continuation_for_run(conn,record.case_id,record.run_id)
        calls=list_calls(conn,case_id=record.case_id,run_id=record.run_id)
        fields.update(limits=record.budget.limits,state_to='INVESTIGATING',inherited_calls=sum(c.origin_run_id is not None for c in calls))
        if parent: refs.update(parent_run_ref=parent.parent_run_id,action_ref=parent.review_action_id)
    elif kind=='REVIEW':
        from adjudicator.storage.ledger import load_result
        result=load_result(conn,case_id=record.case_id,run_id=record.run_id)
        fields.update(state_from='INVESTIGATING',state_to='AWAITING_REVIEW',stop_reason=result.stop_reason)
    elif kind in ('FAILED','CANCELLED'): fields['state_to']=kind
    elif kind=='RECOVERED': fields['state_to']='INVESTIGATING'
    # Dedicated call completion events carry their exact receipt, not a guess
    # from the latest row (inherited calls must never appear as fresh work).
    if kind in ('CALL_COMPLETED','CALL_UNKNOWN','RESERVED'): return
    append_trace(conn,record.case_id,record.run_id,mapped.get(kind,kind),at,refs=refs,**fields)


def call_trace(conn, record, call, kind, at, **extra):
    elapsed=None if call.status!='COMPLETED' or call.completed_at is None or call.completed_at<call.started_at else round((call.completed_at-call.started_at)*1000)
    if call.operation=='preparation': elapsed=None
    response=call.response if isinstance(call.response,dict) else {}
    not_started=response=={'dispatch':'NOT_STARTED'}
    used=0 if not_started else response.get('total_tokens')
    used=used if type(used) is int and used>=0 else None
    name=response.get('model_id')
    models={'gpt-5-nano','gpt-5-nano-2025-08-07','fake','fake-model','fake-verifier'}
    refs={'call_ref':call.call_id,'attempt_ref':call.tool_attempt_id,'evidence_refs':call.evidence_ids,
          'origin_run_ref':call.origin_run_id}
    if isinstance(name,str): refs['model_ref']=name
    append_trace(conn,record.case_id,record.run_id,kind,at,refs=refs,counters=record.budget.counters,
        stop_reason=record.budget.stop_reason,fence=record.fence,operation=call.operation,
        call_status=call.status,dispatch_state='NOT_STARTED' if not_started else 'BOUND' if call.request_hash else None,
        reserved_output=call.reserved_output,tokens_used=used,
        usage_known=(not_started or response.get('usage_known') is True) if call.kind=='MODEL' and kind in ('CALL_COMPLETED','CALL_UNKNOWN') else None,
        duration_ms=elapsed,model=(name if name in models else 'OTHER') if isinstance(name,str) else None,**extra)


@contextmanager
def _snapshot(conn):
    # WAL readers need one snapshot across rows and counters. A caller-owned
    # transaction stays owned by that caller; exporting must never commit it.
    own=not conn.in_transaction
    if own: conn.execute('BEGIN')
    try:
        yield
        if own: conn.execute('COMMIT')
    except BaseException:
        if own and conn.in_transaction: conn.rollback()
        raise


def export_trace(conn, *, case_id, run_id):
    from adjudicator.storage.execution import list_calls, load_execution
    from adjudicator.storage.continuations import continuation_for_run
    with _snapshot(conn):
        _,key,mode=_context(conn,case_id,run_id)
        rows=conn.execute('SELECT sequence,event_json,previous_digest,digest FROM run_traces WHERE case_id=? AND run_id=? ORDER BY sequence LIMIT ?',
                          (case_id,run_id,MAX_EVENTS+1)).fetchall()
        if len(rows)>MAX_EVENTS: raise Conflict('trace event allowance exceeded')
        events=[]; previous='0'*64
        case_ref,run_ref=opaque_ref(key,'case',case_id),opaque_ref(key,'run',run_id)
        for expected,row in enumerate(rows,1):
            item=_validated_row(row,key,case_id,run_id,mode)
            if row[0]!=expected or row[2]!=previous:
                raise Conflict('trace order or chain is corrupt')
            events.append(item);previous=row[3]
        head=conn.execute('SELECT sequence,digest FROM run_trace_heads WHERE case_id=? AND run_id=?',(case_id,run_id)).fetchone()
        expected_head=(len(events),previous) if events else None
        if head!=expected_head:
            raise Conflict('trace head and event history disagree')
        exists=conn.execute('SELECT 1 FROM run_execution WHERE case_id=? AND run_id=?',(case_id,run_id)).fetchone()
        record=load_execution(conn,case_id=case_id,run_id=run_id) if exists else None
        calls=list_calls(conn,case_id=case_id,run_id=run_id) if exists else []
        parent=continuation_for_run(conn,case_id,run_id)
        counters=record.budget.counters if record else None
        native=record is not None and record.trace_version=='trace-event-v1'
        if (native and (not events or events[0].kind!='RUN_STARTED')) or (events and events[0].kind=='RUN_STARTED' and record is None):
            raise Conflict('native trace history or execution journal is missing')
        if events and events[0].kind=='RUN_STARTED' and events[0].limits is not None and not native:
            raise Conflict('native trace marker is missing')
        if native and events[0].limits!=record.budget.limits:
            raise Conflict('trace original limits and saved budget disagree')
        if record:
            # The signed history must not lend credibility to inconsistent mutable
            # summary counters. Pending calls are not zero-cost completed calls.
            if (sum(c.kind=='MODEL' for c in calls)!=counters.model_calls
                    or sum(c.kind=='TOOL' for c in calls)!=counters.tool_attempts
                    or sum(c.reserved_output for c in calls)!=counters.tokens_reserved):
                raise Conflict('trace call receipts and budget counters disagree')
            if not record.budget.unknown_usage:
                pending=sorted(c.reserved_output for c in calls if c.kind=='MODEL' and c.status=='PENDING')
                if pending!=sorted(record.budget.pending_outputs):
                    raise Conflict('trace pending calls and reservations disagree')
                total=0
                for call in calls:
                    if call.kind!='MODEL' or call.status=='PENDING': continue
                    reply=call.response
                    if reply=={'dispatch':'NOT_STARTED'}: continue
                    if (call.status!='COMPLETED' or not isinstance(reply,dict)
                            or reply.get('usage_known') is not True
                            or type(reply.get('total_tokens')) is not int or reply['total_tokens']<0):
                        raise Conflict('trace cannot establish known model usage')
                    total+=reply['total_tokens']
                if total!=counters.tokens_used:
                    raise Conflict('trace observed usage and budget disagree')
            if events and record.status!='ACTIVE' and events[-1].counters!=counters:
                raise Conflict('trace terminal checkpoint and budget disagree')
        local=None
        if counters:
            if parent:
                from adjudicator.contracts.schemas import BudgetCounters
                before=parent.approved_budget.counters
                values={name:(getattr(counters,name)-getattr(before,name) if getattr(counters,name) is not None and getattr(before,name) is not None else None)
                    for name in ('model_calls','tool_attempts','replans','tokens_used','tokens_reserved','active_ms')}
                try: local=BudgetCounters(**values)
                except ValueError: raise Conflict('continuation counters decreased') from None
            else: local=counters
        stop=record.budget.stop_reason if record else None
        saved=conn.execute('SELECT result_json FROM evidence_runs WHERE case_id=? AND run_id=?',(case_id,run_id)).fetchone()[0]
        if stop is None and saved is not None:
            from adjudicator.storage.ledger import load_result
            stop=load_result(conn,case_id=case_id,run_id=run_id).stop_reason
        lifecycle={'RUN_STARTED':'ACTIVE','RECOVERED':'ACTIVE','REVIEW_READY':'REVIEW','FAILED':'FAILED','CANCELLED':'CANCELLED'}
        terminal=next((event for event in reversed(events) if event.kind in lifecycle),None)
        if record and terminal:
            if lifecycle[terminal.kind]!=record.status:
                raise Conflict('trace lifecycle and execution status disagree')
            if record.status!='ACTIVE' and terminal.stop_reason!=stop:
                raise Conflict('trace lifecycle and saved stop reason disagree')
        result=SharedTraceExport(case_ref=case_ref,run_ref=run_ref,workflow_mode=mode,
            coverage='NATIVE' if native else 'PARTIAL_LEGACY',
            status=record.status if record else 'LEGACY',limits=record.budget.limits if record else None,
            counters=counters,run_local_counters=local,
            unknown_usage=record.budget.unknown_usage if record else None,
            pending_output_reservations=record.budget.pending_outputs if record else [],
            stop_reason=stop,
            parent_run_ref=opaque_ref(key,'run',parent.parent_run_id) if parent else None,
            inherited_calls=sum(c.origin_run_id is not None for c in calls),events=events,
            limitations=['Synthetic-only prototype; no raw narrative, prompt, reply, reviewer prose, credential or exact coordinate is exported.',
                'Opaque references use the root packet key. Private SQLite routing columns and canonical evidence remain private.',
                'Sequence is commit order; wall timestamps/durations can be uncertain after clock changes and are not pure API latency.',
                'Active counters are cumulative checkpoints, exclude human waiting, and may include conservative interruption charges.',
                'Output reservations do not prove a total-token ceiling; unavailable usage and pricing remain unknown.',
                'Initial local preparation predates durable ownership; inherited calls are history, not new dispatches.',
                'Legacy missing history is not reconstructed. Event integrity does not authenticate an attacker-controlled database.'])
        return result.model_dump(mode='json')


def model_context(system):
    # Exact application-owned templates identify version; arbitrary prompt text
    # is never echoed or treated as metadata/authority.
    from adjudicator.workflows.baseline import SYSTEM_PROMPT as RECOMMENDATION, PROMPT_VERSION
    from adjudicator.verification.policy import SYSTEM_PROMPT as SEMANTIC, VERIFIER_VERSION
    return PROMPT_VERSION if system==RECOMMENDATION else VERIFIER_VERSION if system==SEMANTIC else 'OTHER'
