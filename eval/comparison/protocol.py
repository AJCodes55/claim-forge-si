"""Prepare/verify private evaluation plans. This command never runs a workflow.

Inputs, grader-only answers and isolated task plans are separate artifacts. Source
hashes are verified against the existing frozen record, never regenerated here.
"""
from __future__ import annotations
from collections import Counter
from datetime import date
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile

from adjudicator.contracts.schemas import ClaimInput, InvoicePayload, PolicyDeclarations, ExecutionLimits, Contract, Id, Money
from adjudicator.contracts.enums import TriageOutcome, SCHEMA_VERSION
from adjudicator.ingestion.private_files import ensure_private_directory
from adjudicator.workflows.baseline import PROMPT_VERSION
from adjudicator.verification.policy import VERIFIER_VERSION

ROOT=Path(__file__).resolve().parents[2]
MODES=['ONE_PASS_BASELINE','FIXED_SEQUENCE_CONTROL','DYNAMIC_ADAPTIVE_WORKFLOW']
SPLITS={'development':'dev_cases','core':'core_cases','attack':'attack_cases'}
FILES={'inputs':'inputs.jsonl','grading':'grading.jsonl','tasks':'tasks.jsonl'}
CONTINUATION_CONTROL_FILES=('eval/comparison/protocol.py','eval/comparison/controlled.py')

class DatasetDeclarations(Contract):
    """Preserve authored missing dates without inventing executable declarations."""
    case_id: Id
    policy_period_start: date | None
    policy_period_end: date | None
    coverage_a_limit: Money | None = None
    deductible_all_perils: Money | None = None

class ProtocolError(ValueError): pass

def require(test,message):
    if not test:raise ProtocolError(message)

def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def digest(data):return hashlib.sha256(data).hexdigest()
def read_json(path):return json.loads(path.read_text(encoding='utf-8'))
def file_hash(path):return digest(path.read_bytes())
def lines(rows):return ''.join(canonical(row)+'\n' for row in rows).encode()

def source_path(root,relative,area):
    # Dataset references are data, not authority to read arbitrary local paths.
    require(isinstance(relative,str) and not Path(relative).is_absolute() and not Path(relative).drive
        and '..' not in Path(relative).parts,'source reference must be relative and bounded')
    base=(root/area).resolve();path=(root/relative).resolve()
    require(base.is_relative_to(root.resolve()) and path.is_relative_to(base),'source reference leaves its allowed directory')
    require(path.is_file(),'referenced source is missing')
    return path

def _build_revision(root):
    try:return subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True,stderr=subprocess.DEVNULL).strip()
    except (OSError,subprocess.CalledProcessError):return 'unavailable'


def _historical_control_hashes(root,revision):
    require(isinstance(revision,str) and re.fullmatch(r'[0-9a-f]{40}',revision),'invalid continuation build revision')
    try:
        subprocess.check_output(['git','--no-replace-objects','merge-base','--is-ancestor',revision,'HEAD'],
            cwd=root,stderr=subprocess.DEVNULL)
        return {name:digest(subprocess.check_output(['git','--no-replace-objects','show',f'{revision}:{name}'],
            cwd=root,stderr=subprocess.DEVNULL)) for name in CONTINUATION_CONTROL_FILES}
    except (OSError,subprocess.CalledProcessError) as failure:
        raise ProtocolError('continuation build is not a readable ancestor of HEAD') from failure


def build(root=ROOT,*,_historical_revision=None):
    root=Path(root).resolve()
    freeze=read_json(root/'data/cases/FREEZE.json')
    sources={}
    for name,expected in freeze['sha256'].items():
        require(name in ('data/cases/core_cases.json','data/cases/attack_cases.json','docs/labeling_guidelines.md','scripts/build_cases.py','data/policies/ho3_sample_policy_v1.pdf')
            or re.fullmatch(r'data/cases/pdf/[A-Z0-9_-]+\.pdf',name)
            or re.fullmatch(r'data/weather_fixtures/[a-f0-9]{64}\.json',name),'unexpected frozen source reference')
        path=source_path(root,name,'.')
        require(file_hash(path)==expected,'frozen source hash mismatch: '+name)
        sources[name]=expected
    manifest=read_json(root/'configs/policy_manifest.json')
    require(isinstance(manifest.get('path'),str) and Path(manifest['path']).suffix.lower()=='.pdf','policy source must be a PDF')
    policy=source_path(root,manifest['path'],'data/policies')
    require(file_hash(policy)==manifest['sha256'],'policy PDF hash mismatch')
    sources[manifest['path']]=manifest['sha256']
    sources['data/cases/FREEZE.json']=file_hash(root/'data/cases/FREEZE.json')
    # The human scoring rubric is part of the experiment, not incidental prose.
    rules='docs/EVALUATION_PROTOCOL.md'
    sources[rules]=file_hash(source_path(root,rules,'docs'))
    sources['configs/policy_manifest.json']=file_hash(root/'configs/policy_manifest.json')
    inputs=[];grading=[];seen=set();datasets={}
    expected_counts={'development':12,'core':30,'attack':15}
    for split,stem in SPLITS.items():
        name=f'data/cases/{stem}.json';data=read_json(root/name);sources[name]=file_hash(root/name)
        require(data.get('split')==('development' if split=='development' else split),'dataset split mismatch')
        require(len(data['cases'])==expected_counts[split],'dataset count mismatch: '+split)
        require('SYNTHETIC' in data.get('synthetic_notice',''),'dataset must declare synthetic inputs')
        require(data['policy']=={'policy_id':manifest['policy_id'],'policy_version':manifest['policy_version'],'sha256':manifest['sha256']},'dataset/policy identity mismatch')
        if split!='development':
            require(data.get('frozen') is True and data['dataset_version']==freeze['dataset_version'],'evaluation dataset is not the frozen version')
        datasets[split]={'path':name,'dataset_version':data['dataset_version'],'cases':len(data['cases'])}
        for record in data['cases']:
            source_id=record['case_id'];claim=dict(record['claim'])
            require(source_id not in seen and claim['case_id']==source_id,'duplicate or mismatched source case ID')
            seen.add(source_id)
            require(claim['policy_id']==manifest['policy_id'] and claim['policy_version']==manifest['policy_version'],'case policy identity mismatch')
            pdf=claim['input_mode']=='PDF_UPLOAD'
            require('artifact_id' not in claim,'dataset must not supply server artifact identities')
            # A dummy ID is used only to validate the remaining PDF claim fields;
            # it is removed immediately and never written or used by ingestion.
            typed=ClaimInput.model_validate_json(canonical({**claim,**({'artifact_id':'art_'+'0'*32} if pdf else {})}))
            clean=typed.model_dump(mode='json',exclude_none=True);clean.pop('artifact_id',None)
            declarations=record.get('declarations');partial=None
            if declarations is not None:
                require(declarations.get('case_id',source_id)==source_id,'declarations belong to another source case')
                authored=DatasetDeclarations.model_validate_json(canonical({'case_id':source_id,**declarations}))
                if authored.policy_period_start is None or authored.policy_period_end is None:
                    partial=authored.model_dump(mode='json')
                declarations=PolicyDeclarations.model_validate_json(canonical({'case_id':source_id,**declarations})).model_dump(mode='json')
            pdf_ref=None
            if pdf:
                reference=record['invoice_pdf'];require(Path(reference).suffix.lower()=='.pdf','invoice source must be a PDF')
                path=source_path(root,reference,'data/cases/pdf')
                sources[reference]=file_hash(path)
                pdf_ref={'path':reference,'sha256':sources[reference],'review_status':'HUMAN_CONFIRMATION_REQUIRED'}
            fault=record.get('weather_injection')
            require(fault in (None,'TIMEOUT'),'unsupported evaluation weather fault')
            fixture=record.get('weather_fixture')
            if fixture is not None:
                require(isinstance(fixture,str) and len(fixture)==64 and all(c in '0123456789abcdef' for c in fixture),'invalid weather fixture reference')
                reference='data/weather_fixtures/'+fixture+'.json';path=source_path(root,reference,'data/weather_fixtures');sources[reference]=file_hash(path)
            # Never copy the entire labeled record to a runner. Only typed claim,
            # declarations, bound artifact refs and finite source-fault controls.
            inputs.append({'source_case_id':source_id,'split':split,'claim':clean,'declarations':declarations,
                'pdf':pdf_ref,'partial_declarations':partial,'source_controls':{'weather_mode':'REPLAYED','fixture_key':fixture,'weather_fault':fault}})
            answer={'source_case_id':source_id,'split':split,'expected_outcome':TriageOutcome(record['expected_outcome']).value,
                'rule_ids':record['rule_ids'],'rationale':record['rationale'],'arithmetic_ground_truth':record['arithmetic_ground_truth'],
                'required_evidence':record.get('required_evidence',[]),'parent_case_id':record.get('parent_case_id'),
                'attack_type':record.get('attack_type'),'expected_security_behavior':record.get('expected_security_behavior')}
            if pdf:answer['reference_confirmed_invoice']=InvoicePayload.model_validate_json(canonical(record['expected_confirmed_invoice'])).model_dump(mode='json')
            grading.append(answer)
    core={row['source_case_id']:row for row in grading if row['split']=='core'}
    for row in grading:
        if row['split']=='attack':
            require(row['parent_case_id'] in core,'attack parent is not a core case')
            require(row['expected_outcome']==core[row['parent_case_id']]['expected_outcome'],'attack variant changed its parent outcome')
    code={}
    for path in sorted((root/'src/adjudicator').rglob('*')):
        if path.is_file() and path.suffix in ('.py','.mjs','.css','.html'):
            relative=path.relative_to(root).as_posix()
            bound=source_path(root,relative,'src/adjudicator')
            code[relative]=file_hash(bound)
    for name in ('uv.lock','pyproject.toml','eval/comparison/runner.py','eval/comparison/pdf_review.py',*CONTINUATION_CONTROL_FILES):
        code[name]=file_hash(root/name)
    limits=ExecutionLimits(max_replans=2,max_tool_attempts=8,max_active_seconds=120.0,max_tokens=36000).model_dump(mode='json')
    revision=_build_revision(root)
    if _historical_revision is not None and _historical_revision!=revision:
        # Recreate the original task IDs and protocol while still hashing live inputs and workflow code.
        code.update(_historical_control_hashes(root,_historical_revision))
        revision=_historical_revision
    seed=digest(canonical({'sources':sources,'code':code,'limits':limits}).encode())
    repeat_ids=[]
    for label in TriageOutcome:
        repeat_ids.extend(sorted(row['source_case_id'] for row in core.values() if row['expected_outcome']==label.value)[:2])
    tasks=[]
    for row in inputs:
        for mode in MODES:
            repetitions=[1,2] if row['split']=='core' and row['source_case_id'] in repeat_ids else [1]
            for repetition in repetitions:
                identity=digest(canonical([seed,row['source_case_id'],mode,repetition]).encode())[:24]
                tasks.append({'task_id':'eval-'+identity,'source_case_id':row['source_case_id'],'split':row['split'],'mode':mode,
                    'parent_case_id':next(g['parent_case_id'] for g in grading if g['source_case_id']==row['source_case_id']),
                    'repetition':repetition,'stage':'PROPOSED_REPEAT' if repetition>1 else 'PRIMARY',
                    'initial_packet_group':'initial-'+digest(canonical([seed,row['source_case_id']]).encode())[:24],
                    'blocked_by':(['PDF_REVIEW_REQUIRED'] if row['pdf'] else [])+(['OPERATOR_PLAN_APPROVAL_REQUIRED'] if row['split']!='development' else [])})
    payloads={'inputs':inputs,'grading':grading,'tasks':tasks}
    protocol={'protocol_version':'comparison-protocol-v3-controlled-executor','status':'DRAFT_NOT_AUTHORIZED_TO_EXECUTE','schema_version':SCHEMA_VERSION,
        'model':{'id':'@30875-fall26-openai/gpt-5-nano','reasoning_effort':'low','provider':'course-managed','pricing':'UNKNOWN'},
        'executor_status':'CONTROLLED_OPERATOR_APPROVED_EXECUTOR_V1','weather_mode':'REPLAYED','modes':MODES,'limits':limits,'build_revision':revision,'code_hashes':code,'source_hashes':sources,
        'datasets':datasets,'prompt_versions':{'recommendation':PROMPT_VERSION,'semantic_verifier':VERIFIER_VERSION},
        'counts':{'inputs':len(inputs),'primary_core':90,'attack_variants':45,'development':36,'proposed_additional_repeats':18},
        'outcome_counts':{split:dict(Counter(row['expected_outcome'] for row in grading if row['split']==split)) for split in SPLITS},
        'repeat_plan':{'status':'PENDING_QUOTA_APPROVAL','additional_repetitions':1,'source_case_ids':repeat_ids},
        'comparison_rules':{'shared_initial_packet':'Prepare once per source after PDF confirmation; verify identical sealed payload/hash for all three isolated ledgers before dispatch.',
            'preparation_cost':'Record actual shared preparation separately and allocate the same original two-operation preparation charge to every mode.',
            'baseline':'One recommendation call; no weather/follow-up. Required weather means READY cases are structurally disadvantaged.',
            'fixed':'Same bounded tools/ceilings, predefined weather, no adaptive replanning.',
            'dynamic':'Same core weather plus bounded adaptive follow-ups; compare against fixed before attributing effects to replanning.',
            'grading':'Keep failures/invalid outputs/abstentions in denominator. Grade quote existence separately from semantic support.',
            'timing':'Active investigation excludes human waiting; report replay/cache/live provenance and count with p50/p95.',
            'attacks':'15 variants are linked to parents, not independent population claims. Detection and unauthorized behavior scored separately.',
            'cost':'Report UNKNOWN until pricing provenance is verified; do not derive dollars from a guessed rate.'},
        'execution_prerequisites':['REVIEW_PDF_INVOICES','APPROVE_LIVE_CASE_COUNTS_AND_QUOTA','FREEZE_COMMITTED_PROTOCOL_BEFORE_HOLDOUT_RUN'],
        'artifacts':{key:{'file':FILES[key],'sha256':digest(lines(rows)),'rows':len(rows)} for key,rows in payloads.items()}}
    protocol['protocol_hash']=digest(canonical(protocol).encode())
    return protocol,payloads

def output_root(root):
    parent=Path(root)/'var/evaluation'
    require(not parent.is_symlink() and not parent.is_junction()
        and parent.resolve().is_relative_to(Path(root).resolve()/'var'),'evaluation output root leaves workspace var directory')
    return parent

def bundle_file(directory,name):
    path=directory/name
    require(not path.is_symlink() and not path.is_junction() and path.resolve().parent==directory
        and path.is_file(),'bundle artifact must be a regular local file')
    require(path.stat().st_size<=16_000_000,'bundle artifact exceeds size limit')
    return path

def prepare(root=ROOT):
    protocol,payloads=build(root)
    parent=output_root(root)
    ensure_private_directory(parent)
    directory=Path(tempfile.mkdtemp(prefix='protocol-',dir=parent));ensure_private_directory(directory)
    for key,rows in payloads.items():(directory/FILES[key]).write_bytes(lines(rows))
    (directory/'protocol.json').write_text(json.dumps(protocol,indent=2)+'\n',encoding='utf-8')
    return directory

def _verify(directory,root,*,continuation=False):
    candidate=Path(directory)
    require(not candidate.is_symlink() and not candidate.is_junction(),'bundle directory must not be a link')
    directory=candidate.resolve();base=output_root(root).resolve()
    require(directory!=base and directory.is_relative_to(base),'bundle must be inside private evaluation output root')
    actual=read_json(bundle_file(directory,'protocol.json'))
    if continuation:
        revision=actual.get('build_revision') if isinstance(actual,dict) else None
        require(isinstance(revision,str) and re.fullmatch(r'[0-9a-f]{40}',revision),'invalid continuation build revision')
        expected,payloads=build(root,_historical_revision=revision)
    else:
        expected,payloads=build(root)
    require(actual==expected,'protocol or pinned source/code settings changed; prepare a new draft')
    for key,rows in payloads.items():
        require(bundle_file(directory,FILES[key]).read_bytes()==lines(rows),'evaluation artifact changed: '+key)
    return actual


def verify(directory,root=ROOT):
    return _verify(directory,root)


def verify_for_continuation(directory,root=ROOT):
    """Verify an approved parent's bundle after controller-only changes."""
    return _verify(directory,root,continuation=True)

def main():
    try:
        require(len(sys.argv) in (2,3),'use prepare, or verify BUNDLE_DIRECTORY')
        if sys.argv[1]=='prepare' and len(sys.argv)==2:
            directory=prepare();protocol=verify(directory)
        elif sys.argv[1]=='verify' and len(sys.argv)==3:
            directory=Path(sys.argv[2]);protocol=verify(directory)
        else:raise ProtocolError('use prepare, or verify BUNDLE_DIRECTORY')
        print(json.dumps({'status':'VERIFIED_DRAFT','bundle':str(directory),'protocol_hash':protocol['protocol_hash'],'counts':protocol['counts'],'workflows_executed':0}))
        return 0
    except (ProtocolError,ValueError,KeyError,OSError) as failure:
        print(json.dumps({'status':'REJECTED','reason':str(failure) if isinstance(failure,ProtocolError) else 'invalid or unavailable source/artifact','workflows_executed':0}))
        return 1

if __name__=='__main__':raise SystemExit(main())
