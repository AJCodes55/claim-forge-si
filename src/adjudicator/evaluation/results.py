"""Versioned offline results boundary shared by executor and analysis.

No labels, raw claims, human decisions or model/tool dispatch live here. Validation
proves local structural consistency, not authorization or authentic provenance.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from adjudicator.contracts.schemas import Id, Sha256, InvestigationResult
from adjudicator.contracts.enums import TriageOutcome, WorkflowMode

VERSION='evaluation-results-v1'
Count=Annotated[int,Field(strict=True,ge=0)]
Positive=Annotated[int,Field(strict=True,ge=1)]
Code=Annotated[str,Field(pattern=r'^[A-Z][A-Z0-9_]{1,63}$')]
Revision=Annotated[str,Field(pattern=r'^[a-f0-9]{40}$')]

class StrictRecord(BaseModel):
    model_config=ConfigDict(extra='forbid')

class PlannedTask(StrictRecord):
    task_id: Id
    source_case_id: Id
    split: Literal['development','core','attack']
    mode: WorkflowMode
    input_mode: Literal['STRUCTURED_ENTRY','PDF_UPLOAD']
    repetition: Positive
    parent_case_id: Id | None
    initial_packet_group: Id
    source_input_hash: Sha256

    @model_validator(mode='after')
    def cohort(self):
        if (self.split=='attack')!=(self.parent_case_id is not None):
            raise ValueError('only attack tasks require a parent case')
        if self.parent_case_id==self.source_case_id:raise ValueError('attack cannot be its own parent')
        if self.split!='core' and self.repetition!=1:raise ValueError('only core repeat tasks are supported')
        return self

class Manifest(StrictRecord):
    contract_version: Literal['evaluation-results-v1']
    run_set_id: Id
    protocol_hash: Sha256
    build_revision: Revision
    dataset_version: Annotated[str,Field(min_length=1,max_length=32)]
    policy_id: Id
    policy_version: Annotated[str,Field(min_length=1,max_length=32)]
    policy_hash: Sha256
    execution_profile: Literal['SYNTHETIC_FIXTURE','DEVELOPMENT_FAKE','COURSE_LIVE']
    configured_model_id: Annotated[str,Field(min_length=1,max_length=128)]
    weather_mode: Literal['REPLAYED','CACHED','LIVE']
    tasks: Annotated[list[PlannedTask],Field(min_length=1,max_length=10000)]

    @model_validator(mode='after')
    def plan(self):
        if self.execution_profile=='COURSE_LIVE' and self.configured_model_id!='@30875-fall26-openai/gpt-5-nano':
            raise ValueError('quality runner must use the course-managed nano model')
        if self.execution_profile=='DEVELOPMENT_FAKE' and (self.configured_model_id!='fake-model' or any(t.split!='development' for t in self.tasks)):
            raise ValueError('fake runs must remain development-only')
        ids=set();slots=set();groups={};facts={}
        for task in self.tasks:
            slot=(task.source_case_id,task.mode,task.repetition)
            if task.task_id in ids or slot in slots:raise ValueError('duplicate task ID or source/mode/repetition slot')
            ids.add(task.task_id);slots.add(slot)
            identity=(task.source_case_id,task.source_input_hash)
            if task.initial_packet_group in groups and groups[task.initial_packet_group]!=identity:
                raise ValueError('packet group crosses source inputs')
            groups[task.initial_packet_group]=identity
            source=(task.split,task.parent_case_id,task.source_input_hash,task.initial_packet_group,task.input_mode)
            if task.source_case_id in facts and facts[task.source_case_id]!=source:raise ValueError('source facts differ across paired tasks')
            facts[task.source_case_id]=source
        return self

class TokenUsage(StrictRecord):
    state: Literal['KNOWN','PARTIAL','UNKNOWN']
    total_tokens: Count | None
    reported_tokens_lower_bound: Count | None

    @model_validator(mode='after')
    def certainty(self):
        if self.state=='KNOWN':
            if self.total_tokens is None or self.reported_tokens_lower_bound!=self.total_tokens:
                raise ValueError('known usage requires equal total and reported tokens')
        elif self.state=='PARTIAL':
            if self.total_tokens is not None or self.reported_tokens_lower_bound is None:
                raise ValueError('partial usage has only a reported lower bound')
        elif self.total_tokens is not None or self.reported_tokens_lower_bound is not None:
            raise ValueError('unknown usage cannot be replaced by zero')
        return self

class Counters(StrictRecord):
    model_calls: Count | None
    tool_attempts: Count | None
    replans: Count | None
    tokens: TokenUsage

class Timing(StrictRecord):
    active_ms: Count | None
    setup_ms: Count | None
    human_wait_ms: Count | None
    wall_ms: Count | None

class ArtifactRef(StrictRecord):
    path: Annotated[str,Field(min_length=1,max_length=240,pattern=r'^[A-Za-z0-9_./-]+$')]
    sha256: Sha256

    @model_validator(mode='after')
    def bounded(self):
        if any(part in ('','.','..') for part in self.path.split('/')) or any(c in self.path for c in (':',chr(92))) or self.path.startswith('/'):
            raise ValueError('artifact path must be bounded and relative')
        if self.path.split('/')[0]!='artifacts':raise ValueError('saved artifacts must be inside artifacts/')
        return self

class ResultRecord(StrictRecord):
    contract_version: Literal['evaluation-results-v1']
    run_set_id: Id
    protocol_hash: Sha256
    build_revision: Revision
    task: PlannedTask
    status: Literal['SAVED_RESULT','FAILED','BLOCKED','CANCELLED','INVALID_OUTPUT','INTERRUPTED_UNKNOWN','NO_RESULT']
    run_id: Id | None
    packet_hash: Sha256 | None
    prediction: TriageOutcome | None
    reason_code: Code | None
    diagnostic_codes: Annotated[list[Code],Field(max_length=30)]
    counters: Counters
    timing: Timing
    result_artifact: ArtifactRef | None
    evidence_artifact: ArtifactRef | None
    trace_artifact: ArtifactRef | None
    review_receipt_hash: Sha256 | None

    @model_validator(mode='after')
    def terminal(self):
        if self.status=='SAVED_RESULT':
            if self.prediction is None or self.run_id is None or self.packet_hash is None or self.result_artifact is None:
                raise ValueError('saved result needs code-decided prediction, run, packet and saved artifact')
            if self.task.input_mode=='PDF_UPLOAD' and self.review_receipt_hash is None:raise ValueError('saved PDF results require confirmed-review lineage')
        elif self.prediction is not None or self.result_artifact is not None:
            raise ValueError('non-result statuses must map to NO_RESULT, not a prediction')
        if self.status!='SAVED_RESULT' and self.reason_code is None:raise ValueError('non-result status requires a reason code')
        if self.status=='BLOCKED' and (self.run_id is not None or any(v!=0 for v in (self.counters.model_calls,self.counters.tool_attempts,self.counters.replans))):
            raise ValueError('blocked means no dispatch with known zero attempts')
        if self.status=='BLOCKED' and (self.counters.tokens.state!='KNOWN' or self.counters.tokens.total_tokens!=0):
            raise ValueError('blocked no-dispatch usage is known zero')
        if self.status=='INTERRUPTED_UNKNOWN' and self.counters.tokens.state=='KNOWN':
            raise ValueError('interrupted uncertain usage cannot claim known total tokens')
        return self


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)


def validate_records(manifest,records,*,require_complete=False,for_quality=False,expected_manifest=None):
    """Validate before aggregation; exact duplicate deliveries dedupe, conflicts fail.

    Missing records remain named planned tasks. No denominator or outcome metric
    is calculated here, and no newest-record-wins selection hides failures.
    """
    # Revalidate model instances as well as JSON: model_copy/model_construct can
    # bypass Pydantic validators in a future exporter or consumer.
    manifest=Manifest.model_validate_json(canonical(manifest.model_dump(mode='json',warnings=False)))
    if expected_manifest is not None:expected_manifest=Manifest.model_validate_json(canonical(expected_manifest.model_dump(mode='json',warnings=False)))
    plan={task.task_id:task for task in manifest.tasks};unique={};packets={};reviews={};duplicates=0
    for record in records:
        record=ResultRecord.model_validate_json(canonical(record.model_dump(mode='json',warnings=False)))
        if (record.run_set_id,record.protocol_hash,record.build_revision)!=(manifest.run_set_id,manifest.protocol_hash,manifest.build_revision):
            raise ValueError('record provenance does not match manifest')
        if record.task.task_id not in plan or record.task!=plan[record.task.task_id]:raise ValueError('result is not its exact planned task')
        key=record.task.task_id
        if key in unique:
            if record!=unique[key]:raise ValueError('conflicting terminal records for one task')
            duplicates+=1;continue
        unique[key]=record
        if record.packet_hash is not None:
            group=record.task.initial_packet_group
            if group in packets and packets[group]!=record.packet_hash:raise ValueError('paired tasks do not share their initial packet')
            packets[group]=record.packet_hash
        if record.review_receipt_hash is not None:
            group=record.task.initial_packet_group
            if group in reviews and reviews[group]!=record.review_receipt_hash:raise ValueError('paired tasks have different review lineage')
            reviews[group]=record.review_receipt_hash
    missing=sorted(set(plan)-set(unique))
    if require_complete and missing:raise ValueError('planned tasks are missing terminal records')
    if expected_manifest is not None and manifest!=expected_manifest:raise ValueError('manifest differs from externally pinned execution plan')
    if for_quality and (manifest.execution_profile!='COURSE_LIVE' or missing or expected_manifest is None or any(t.split=='development' for t in manifest.tasks)):
        raise ValueError('quality analysis requires a complete externally pinned course-live plan; fixture/fake records are not quality evidence')
    return {'contract_version':VERSION,'status':'INCOMPLETE' if missing else 'VALID',
        'execution_profile':manifest.execution_profile,'planned':len(plan),'terminal':len(unique),
        'exact_duplicates':duplicates,'missing_task_ids':missing,
        'status_counts':{s:sum(r.status==s for r in unique.values()) for s in sorted({r.status for r in unique.values()})},
        'externally_pinned':expected_manifest is not None,
        'quality_input_structure_valid':manifest.execution_profile=='COURSE_LIVE' and not missing and expected_manifest is not None and all(t.split!='development' for t in manifest.tasks)}


def _read(root,relative,limit=16*1024*1024):
    ref=Path(relative)
    if ref.is_absolute() or ref.drive or any(p in ('.','..') for p in ref.parts):raise ValueError('unsafe bundle path')
    path=root
    for part in ref.parts:
        path=path/part
        if path.is_symlink() or path.is_junction():raise ValueError('linked bundle artifacts are not accepted')
    if not path.resolve().is_relative_to(root) or not path.is_file():raise ValueError('missing or unsafe bundle artifact')
    with path.open('rb') as file:data=file.read(limit+1)
    if len(data)>limit:raise ValueError('oversized results artifact')
    return data


def validate_bundle(directory,*,require_complete=False,for_quality=False,expected_manifest_sha256=None):
    candidate=Path(directory)
    if candidate.is_symlink() or candidate.is_junction():raise ValueError('bundle root must not be linked')
    root=candidate.resolve()
    manifest_bytes=_read(root,'manifest.json')
    if expected_manifest_sha256 is not None and hashlib.sha256(manifest_bytes).hexdigest()!=expected_manifest_sha256:raise ValueError('manifest bytes differ from externally pinned hash')
    manifest=Manifest.model_validate_json(manifest_bytes)
    raw=_read(root,'task_results.jsonl').decode('utf-8')
    records=[ResultRecord.model_validate_json(line) for line in raw.splitlines() if line.strip()]
    summary=validate_records(manifest,records,require_complete=require_complete,for_quality=for_quality,
        expected_manifest=manifest if expected_manifest_sha256 is not None else None)
    for record in records:
        for ref in (record.result_artifact,record.evidence_artifact,record.trace_artifact):
            if ref and hashlib.sha256(_read(root,ref.path)).hexdigest()!=ref.sha256:raise ValueError('saved artifact hash mismatch')
        if record.status=='SAVED_RESULT' and manifest.execution_profile!='SYNTHETIC_FIXTURE':
            saved=InvestigationResult.model_validate_json(_read(root,record.result_artifact.path))
            if (saved.case_id,saved.run_id,saved.workflow_mode,saved.packet_hash,saved.triage_outcome)!=(
                    record.task.source_case_id,record.run_id,record.task.mode,record.packet_hash,record.prediction):
                raise ValueError('normalized prediction/identity differs from saved code-decided result')
            if (saved.counters.model_calls,saved.counters.tool_attempts,saved.counters.replans,saved.counters.active_ms)!=(
                    record.counters.model_calls,record.counters.tool_attempts,record.counters.replans,record.timing.active_ms):
                raise ValueError('normalized counters differ from saved result')
            if saved.counters.tokens_used!=record.counters.tokens.total_tokens:raise ValueError('normalized token total differs from saved result')
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('directory',type=Path)
    parser.add_argument('--require-complete',action='store_true');parser.add_argument('--for-quality',action='store_true')
    parser.add_argument('--expected-manifest-sha256',help='hash obtained from the externally approved frozen execution plan')
    args=parser.parse_args()
    try:
        report=validate_bundle(args.directory,require_complete=args.require_complete,for_quality=args.for_quality,expected_manifest_sha256=args.expected_manifest_sha256)
        print(json.dumps(report));return 0
    except Exception as failure:
        # Validation details can contain untrusted field values; never echo them.
        print(json.dumps({'status':'REJECTED','failure_type':type(failure).__name__}));return 1

if __name__=='__main__':raise SystemExit(main())
