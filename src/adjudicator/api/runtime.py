"""Single-process bounded worker backed by saved receipts, independent of ASGI."""
import hashlib
import json
import os
import sqlite3
import threading
import uuid
from pathlib import Path
from contextlib import closing

from adjudicator.contracts.api import ApiJobConfig
from adjudicator.contracts.schemas import ExecutionLimits
from adjudicator.ingestion.errors import Conflict
from adjudicator.ingestion.private_files import ensure_private_directory
from adjudicator.storage.db import connect
from adjudicator.storage.api_jobs import claim_next,command,finish_job,reconcile_startup


def configuration(settings,index):
    limits=ExecutionLimits(max_replans=settings.max_replans,max_tool_attempts=settings.max_tool_attempts,
        max_active_seconds=settings.max_active_seconds,max_tokens=settings.max_tokens)
    # Pin nonsecret execution choices. Key rotation never persists/hashes keys;
    # HTTP callers cannot supply these settings or widen a saved allowance.
    public={'app_profile':settings.app_profile,'limits':limits.model_dump(),'weather_mode':settings.weather_mode.value,
        'endpoint':settings.course_llm_base_url.rstrip('/'),'model':settings.course_llm_model,
        'reasoning_effort':settings.course_llm_reasoning_effort,'policy_id':index.policy_id,
        'policy_version':index.policy_version,'policy_sha256':index.provenance.get('source_sha256')}
    if not public['policy_sha256']:raise Conflict('API workers require a verified policy source')
    fingerprint=hashlib.sha256(json.dumps(public,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return ApiJobConfig(limits=limits,weather_mode=settings.weather_mode,fingerprint=fingerprint)


class ProcessLock:
    """One API coordinator per canonical DB; OS releases the lock on process exit."""
    def __init__(self,database):
        database=Path(database).resolve()
        self.root=database.parent/'api_runtime'
        key=hashlib.sha256(os.path.normcase(str(database)).encode()).hexdigest()
        self.path=self.root/(key+'.lock')
        self.fd=None
        self.guard=threading.Lock()

    def acquire(self):
        ensure_private_directory(self.root)
        if self.path.is_symlink() or (self.path.exists() and not self.path.is_file()):
            raise Conflict('API process lock path is not a regular file')
        flags=os.O_RDWR|os.O_CREAT|getattr(os,'O_NOFOLLOW',0)
        fd=os.open(self.path,flags,0o600)
        os.set_inheritable(fd,False)
        try:
            if os.fstat(fd).st_size==0:os.write(fd,b'0')
            os.lseek(fd,0,os.SEEK_SET)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(fd,msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise Conflict('another API process already owns this database') from None
        self.fd=fd

    def release(self):
        with self.guard:
            fd,self.fd=self.fd,None
            if fd is None:return
            try:
                os.lseek(fd,0,os.SEEK_SET)
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(fd,msvcrt.LK_UNLCK,1)
                else:
                    import fcntl
                    fcntl.flock(fd,fcntl.LOCK_UN)
            finally:os.close(fd)


class JobRunner:
    def __init__(self,settings,index,client_factory):
        self.settings,self.index,self.client_factory=settings,index,client_factory
        self.config=configuration(settings,index)
        self.owner=uuid.uuid4().hex
        self.process_lock=ProcessLock(settings.sqlite_path)
        self.stopping=threading.Event()
        self.wake=threading.Event()
        self.thread=None

    def start(self):
        if self.thread is not None and self.thread.is_alive():
            raise Conflict('API worker is already running')
        self.stopping.clear()
        self.wake.clear()
        self.process_lock.acquire()
        try:
            with closing(connect(self.settings.sqlite_path)) as conn:reconcile_startup(conn)
            self.thread=threading.Thread(target=self._loop,name='adjudicator-api-worker',daemon=True)
            self.thread.start()
        except BaseException:
            self.process_lock.release()
            raise

    def notify(self):self.wake.set()

    def stop(self):
        self.stopping.set();self.wake.set()
        if self.thread:
            self.thread.join(timeout=self.settings.max_active_seconds+15)
            if self.thread.is_alive():
                # Keep ownership until that worker really stops. A new server
                # must not mistake this still-live process for a crashed one.
                raise RuntimeError('API worker has not stopped; process ownership retained')
        self.process_lock.release()

    def _execute(self,conn,job):
        if job.config!=self.config:
            finish_job(conn,job,'FAILED',failure_code='CONFIG_CHANGED')
            return
        from adjudicator.workflows.investigation import investigate_case
        from adjudicator.workflows.resume import resume_case
        clients=[]
        def factory():
            client=self.client_factory();clients.append(client);return client
        try:
            request=command(job)
            if job.operation=='INVESTIGATE':
                investigate_case(conn,case_id=request.case_id,run_id=job.run_id,
                    expected_case_version=request.expected_case_version,workflow_mode=request.workflow_mode,
                    index=self.index,client_factory=factory,weather_mode=job.config.weather_mode,
                    **job.config.limits.model_dump())
            else:
                result=resume_case(conn,request,index=self.index,client_factory=factory,
                                   weather_mode=job.config.weather_mode)
                if result.run_id!=job.run_id:raise Conflict('resume result differs from accepted child run')
            finish_job(conn,job,'SUCCEEDED')
        except Conflict:
            finish_job(conn,job,'CONFLICT',failure_code='STATE_CONFLICT')
        except sqlite3.Error:
            # If even this receipt write fails, RUNNING remains durable. It is
            # reconciled on restart/poll; it is never put back on the work queue.
            finish_job(conn,job,'FAILED',failure_code='DATABASE_UNAVAILABLE')
        except Exception:
            finish_job(conn,job,'FAILED',failure_code='INTERNAL_ERROR')
        finally:
            for client in clients:
                closer=getattr(client,'close',None)
                if callable(closer):
                    try:closer()
                    except Exception:pass  # cleanup never changes a committed result

    def _loop(self):
        try:
            while not self.stopping.is_set():
                conn=None
                try:
                    conn=connect(self.settings.sqlite_path)
                    job=claim_next(conn,self.owner)
                    if job:self._execute(conn,job)
                except (sqlite3.Error,Conflict):
                    # No raw exception text (which can contain private input).
                    # Saved queued/running receipts remain available to inspect.
                    job=None
                finally:
                    if conn is not None:conn.close()
                if job is None:
                    self.wake.wait(.2);self.wake.clear()
        finally:self.process_lock.release()
