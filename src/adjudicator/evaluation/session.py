"""Private whole-session model reservations. No replay or secret/prompt storage."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

from adjudicator.llm.client import ModelReply
from adjudicator.storage.db import transaction


class SessionJournal:
    def __init__(self,path,*,max_calls,max_reserved_output):
        if type(max_calls) is not int or max_calls<=0 or type(max_reserved_output) is not int or max_reserved_output<=0:raise ValueError('positive integer session ceilings are required')
        self.path=Path(path);self.max_calls=max_calls;self.max_reserved_output=max_reserved_output

    def _open(self):
        if self.path.is_symlink() or self.path.is_junction() or not self.path.is_file():raise ValueError('session journal is missing or linked')
        return sqlite3.connect(self.path,isolation_level=None,timeout=10)

    def initialize(self,tasks):
        with closing(self._open()) as conn:
            conn.executescript("""PRAGMA journal_mode=WAL;
            CREATE TABLE session_state (id INTEGER PRIMARY KEY, phase TEXT NOT NULL,approved_hash TEXT);
            INSERT INTO session_state VALUES (1,'PREPARED',NULL);
            CREATE TABLE tasks (task_id TEXT PRIMARY KEY,status TEXT NOT NULL,code TEXT,setup_ms INTEGER);
            CREATE TABLE shared_setup (source_case_id TEXT PRIMARY KEY,preparation_ms INTEGER NOT NULL,outside_ms INTEGER NOT NULL);
            CREATE TABLE calls (id INTEGER PRIMARY KEY,task_id TEXT NOT NULL,status TEXT NOT NULL,
              reserved_output INTEGER NOT NULL,request_hash TEXT NOT NULL,total_tokens INTEGER);
            """)
            conn.executemany("INSERT INTO tasks VALUES (?,'PENDING',NULL,NULL)",[(t,) for t in tasks])

    def claim(self,approved_plan_sha256):
        with closing(self._open()) as conn,transaction(conn):
            if conn.execute('SELECT COUNT(*) FROM calls').fetchone()[0] or conn.execute("SELECT COUNT(*) FROM tasks WHERE status!='PENDING'").fetchone()[0]:raise ValueError('execution plan already consumed; journal contains prior work')
            changed=conn.execute("UPDATE session_state SET phase='CLAIMED',approved_hash=? WHERE phase='PREPARED'",(approved_plan_sha256,)).rowcount
            if changed!=1:raise ValueError('execution plan already consumed; only export/recovery is allowed')

    def approval(self):
        with closing(self._open()) as conn:return conn.execute('SELECT approved_hash FROM session_state').fetchone()[0]

    def _validate_calls(self,calls):
        if len(calls)>self.max_calls or sum(c[3] for c in calls)>self.max_reserved_output:raise ValueError('session allowance journal is inconsistent')
        for call in calls:
            if call[2] not in ('PENDING','KNOWN','UNKNOWN','INTERRUPTED_UNKNOWN') or type(call[3]) is not int or call[3]<=0:
                raise ValueError('invalid session reservation')
            if (call[2]=='KNOWN' and (type(call[4]) is not int or call[4]<0)) or (call[2]!='KNOWN' and call[4] is not None):
                raise ValueError('invalid session usage certainty')

    def state(self):
        with closing(self._open()) as conn:
            phase=conn.execute('SELECT phase FROM session_state').fetchone()[0]
            calls=conn.execute('SELECT id,task_id,status,reserved_output,total_tokens FROM calls ORDER BY id').fetchall()
            tasks=conn.execute('SELECT task_id,status,code,setup_ms FROM tasks ORDER BY task_id').fetchall()
            self._validate_calls(calls)
            return phase,calls,tasks

    def available(self):
        phase,calls,_=self.state()
        return phase=='CLAIMED' and len(calls)<self.max_calls and sum(c[3] for c in calls)<self.max_reserved_output and all(c[2]=='KNOWN' for c in calls)

    def task(self,task_id,status,code=None,setup_ms=None):
        with closing(self._open()) as conn,transaction(conn):
            if conn.execute('SELECT phase FROM session_state').fetchone()[0]!='CLAIMED':raise ValueError('session is fenced')
            previous='PENDING' if status=='STARTED' or code=='PREPARATION_FAILED' else 'STARTED'
            if status not in ('STARTED','SAVED_RESULT','FAILED'):raise ValueError('invalid task state')
            changed=conn.execute('UPDATE tasks SET status=?,code=?,setup_ms=? WHERE task_id=? AND status=?',(status,code,setup_ms,task_id,previous)).rowcount
            if changed!=1:raise ValueError('task cannot start or finalize twice')

    def shared_setup(self,source_case_id,preparation_ms,outside_ms):
        with closing(self._open()) as conn,transaction(conn):
            if conn.execute('SELECT phase FROM session_state').fetchone()[0]!='CLAIMED':raise ValueError('session is fenced')
            conn.execute('INSERT INTO shared_setup VALUES (?,?,?)',(source_case_id,preparation_ms,outside_ms))

    def setup_records(self):
        with closing(self._open()) as conn:return conn.execute('SELECT source_case_id,preparation_ms,outside_ms FROM shared_setup ORDER BY source_case_id').fetchall()

    def finish(self):
        with closing(self._open()) as conn,transaction(conn):
            conn.execute("UPDATE session_state SET phase='FINISHED' WHERE phase='CLAIMED'")

    def halt(self):
        with closing(self._open()) as conn,transaction(conn):
            conn.execute("UPDATE session_state SET phase='HALTED' WHERE phase='CLAIMED'")
            conn.execute("UPDATE calls SET status='INTERRUPTED_UNKNOWN' WHERE status='PENDING'")

    def reserve(self,task_id,system,user,requested):
        if type(requested) is not int or requested<=0:raise ValueError('invalid output reservation')
        with closing(self._open()) as conn,transaction(conn):
            phase=conn.execute('SELECT phase FROM session_state').fetchone()[0]
            calls=conn.execute('SELECT id,task_id,status,reserved_output,total_tokens FROM calls').fetchall()
            self._validate_calls(calls)
            active=conn.execute('SELECT status FROM tasks WHERE task_id=?',(task_id,)).fetchone()
            if phase!='CLAIMED' or active!=('STARTED',) or len(calls)>=self.max_calls or any(c[2]!='KNOWN' for c in calls):return None
            cap=min(requested,self.max_reserved_output-sum(c[3] for c in calls))
            if cap<=0:return None
            # Reserve durably before network I/O; prompts are hashed, never stored.
            digest=hashlib.sha256(json.dumps([system,user],ensure_ascii=True).encode()).hexdigest()
            call_id=conn.execute("INSERT INTO calls(task_id,status,reserved_output,request_hash) VALUES (?,'PENDING',?,?)",(task_id,cap,digest)).lastrowid
            return call_id,cap

    def settle(self,call_id,total):
        known=type(total) is int and total>=0
        with closing(self._open()) as conn,transaction(conn):
            phase=conn.execute('SELECT phase FROM session_state').fetchone()[0]
            if phase!='CLAIMED':return False
            changed=conn.execute("UPDATE calls SET status=?,total_tokens=? WHERE id=? AND status='PENDING'",('KNOWN' if known else 'UNKNOWN',total if known else None,call_id)).rowcount
            return changed==1


class SessionClient:
    """Wrap the course client with global durable call/output allowances."""
    def __init__(self,client,journal,task_id):
        self.client=client;self.journal=journal;self.task_id=task_id;self.model_id=client.model_id

    def complete(self,system,user,*,max_output_tokens,deadline_s):
        reservation=self.journal.reserve(self.task_id,system,user,max_output_tokens)
        if reservation is None:
            return ModelReply(ok=False,model_id=self.model_id,error_kind='UNAVAILABLE',error='SESSION_ALLOWANCE_STOP',usage=None)
        call_id,cap=reservation
        try:
            reply=self.client.complete(system,user,max_output_tokens=cap,deadline_s=deadline_s)
            total=reply.usage.get('total_tokens') if isinstance(reply.usage,dict) else None
            if not self.journal.settle(call_id,total):
                return ModelReply(ok=False,model_id=self.model_id,error_kind='UNAVAILABLE',error='SESSION_FENCED',usage=None)
            return reply
        except BaseException:
            self.journal.settle(call_id,None)
            raise

    def close(self):
        if hasattr(self.client,'close'):self.client.close()
