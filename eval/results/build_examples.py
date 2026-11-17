"""Generate public synthetic contract fixtures/schemas, never measured results."""
import hashlib
import json
from pathlib import Path
from adjudicator.evaluation.results import Manifest,ResultRecord,VERSION,canonical

ROOT=Path(__file__).resolve().parent


def build(directory=ROOT):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    fixture=directory/'examples';fixture.mkdir(exist_ok=True)
    modes=['ONE_PASS_BASELINE','FIXED_SEQUENCE_CONTROL','DYNAMIC_ADAPTIVE_WORKFLOW']
    tasks=[];records=[]
    statuses=['SAVED_RESULT','SAVED_RESULT','SAVED_RESULT','FAILED','BLOCKED','CANCELLED','INVALID_OUTPUT','INTERRUPTED_UNKNOWN','NO_RESULT']
    outcomes=['READY_FOR_REVIEW','NEEDS_INFORMATION','FLAGGED_FOR_INVESTIGATION']
    manifest={'contract_version':VERSION,'run_set_id':'SYNTHETIC-EXAMPLE-ONLY','protocol_hash':'a'*64,'build_revision':'b'*40,
        'dataset_version':'SYNTHETIC-ONLY','policy_id':'SYNTHETIC-POLICY','policy_version':'fixture-v1','policy_hash':'c'*64,
        'execution_profile':'SYNTHETIC_FIXTURE','configured_model_id':'fixture-no-model','weather_mode':'REPLAYED','tasks':tasks}
    for n,status in enumerate(statuses):
        source=n//3+1
        task={'task_id':f'SYN-TASK-{n+1:03}','source_case_id':f'SYN-CASE-{source:03}','split':'development','mode':modes[n%3],
            'input_mode':'STRUCTURED_ENTRY','repetition':1,'parent_case_id':None,'initial_packet_group':f'SYN-GROUP-{source:03}',
            'source_input_hash':str(source)*64}
        tasks.append(task)
        saved=status=='SAVED_RESULT';blocked=status=='BLOCKED';unknown=status in ('INTERRUPTED_UNKNOWN','NO_RESULT')
        record={'contract_version':VERSION,'run_set_id':manifest['run_set_id'],'protocol_hash':manifest['protocol_hash'],
            'build_revision':manifest['build_revision'],'task':task,'status':status,'run_id':None if blocked else f'SYN-RUN-{n+1:03}',
            'packet_hash':None if blocked else str(source+3)*64,'prediction':outcomes[n] if saved else None,
            'reason_code':None if saved else {'FAILED':'MODEL_TIMEOUT','BLOCKED':'INPUT_NOT_READY','CANCELLED':'USER_CANCELLED',
                'INVALID_OUTPUT':'MALFORMED_MODEL_REPLY','INTERRUPTED_UNKNOWN':'WORKER_LOST','NO_RESULT':'RESULT_MISSING'}[status],
            'diagnostic_codes':['MODEL_FALLBACK'] if n==1 else [],
            'counters':{'model_calls':0 if blocked else None if unknown else 1,'tool_attempts':0 if blocked else 2,'replans':0,
                'tokens':{'state':'UNKNOWN' if unknown else 'PARTIAL' if status=='FAILED' else 'KNOWN',
                    'total_tokens':None if unknown or status=='FAILED' else 0 if blocked else 100,
                    'reported_tokens_lower_bound':None if unknown else 50 if status=='FAILED' else 0 if blocked else 100}},
            'timing':{'active_ms':None if unknown else 0 if blocked else 250,'setup_ms':10,'human_wait_ms':None,'wall_ms':None},
            'result_artifact':None,'evidence_artifact':None,'trace_artifact':None,'review_receipt_hash':None}
        if saved:
            folder=fixture/'artifacts'/task['task_id'];folder.mkdir(parents=True,exist_ok=True)
            # This payload is visibly a fixture, not an InvestigationResult or
            # source evidence. Real exporters hash actual sanitized saved artifacts.
            data=(canonical({'synthetic_fixture_only':True,'prediction':record['prediction']})+'\n').encode()
            (folder/'result.json').write_bytes(data)
            record['result_artifact']={'path':f'artifacts/{task["task_id"]}/result.json','sha256':hashlib.sha256(data).hexdigest()}
        records.append(ResultRecord.model_validate_json(canonical(record)))
    typed=Manifest.model_validate_json(canonical(manifest))
    (fixture/'manifest.json').write_text(json.dumps(typed.model_dump(mode='json'),indent=2)+'\n',encoding='utf-8')
    (fixture/'task_results.jsonl').write_text(''.join(canonical(r.model_dump(mode='json'))+'\n' for r in records),encoding='utf-8')
    for name,model in [('manifest',Manifest),('result',ResultRecord)]:
        (directory/(name+'.schema.json')).write_text(json.dumps(model.model_json_schema(),indent=2,sort_keys=True)+'\n',encoding='utf-8')
    return fixture

if __name__=='__main__':print(build())
