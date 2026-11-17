"""Atomic global reservations and fencing; no transport or workflow required."""
from concurrent.futures import ThreadPoolExecutor
import sqlite3
import threading

import pytest

from adjudicator.evaluation.session import SessionJournal,SessionClient
from adjudicator.llm.client import ModelReply

@pytest.fixture
def journal(tmp_path):
    path=tmp_path/'session.sqlite3';path.touch()
    value=SessionJournal(path,max_calls=2,max_reserved_output=100)
    value.initialize(['task-one','task-two']);value.claim('a'*64)
    value.task('task-one','STARTED');value.task('task-two','STARTED')
    return value


def test_concurrent_reservations_do_not_overspend_or_create_two_inflight_calls(journal):
    barrier=threading.Barrier(2)
    def reserve(task):barrier.wait(timeout=5);return journal.reserve(task,'system','synthetic input',80)
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(reserve,['task-one','task-two']))
    allocated=[r for r in results if r is not None]
    assert len(allocated)==1 and allocated[0][1]==80
    journal.settle(allocated[0][0],10)
    second=journal.reserve('task-two','system','synthetic input',80)
    assert second[1]==20
    journal.settle(second[0],10)
    assert journal.reserve('task-one','system','synthetic input',1) is None
    assert sum(c[3] for c in journal.state()[1])==100


def test_unknown_reply_and_fencing_prevent_any_later_dispatch(journal):
    class Client:
        model_id='synthetic-client'
        def __init__(self):self.calls=0
        def complete(self,*a,**kw):
            self.calls+=1;journal.halt()
            return ModelReply(ok=True,model_id=self.model_id,content='synthetic',usage={'total_tokens':10})
    inner=Client();client=SessionClient(inner,journal,'task-one')
    reply=client.complete('system','synthetic input',max_output_tokens=20,deadline_s=1)
    assert reply.usage is None and not reply.ok
    client.complete('system','synthetic input',max_output_tokens=20,deadline_s=1)
    assert inner.calls==1 and journal.state()[1][0][2]=='INTERRUPTED_UNKNOWN'
    assert journal.approval()=='a'*64


def test_task_and_call_cannot_be_finalized_twice(journal):
    reservation=journal.reserve('task-one','system','synthetic input',20)
    assert journal.settle(reservation[0],5)
    assert journal.settle(reservation[0],99) is False
    journal.task('task-one','SAVED_RESULT')
    with pytest.raises(ValueError,match='twice'):journal.task('task-one','STARTED')
    with pytest.raises(ValueError,match='twice'):journal.task('task-one','FAILED')
    assert journal.state()[1][0][4]==5


def test_reset_phase_alone_cannot_replay_prior_calls(journal):
    reservation=journal.reserve('task-one','system','synthetic input',20);journal.settle(reservation[0],5)
    with sqlite3.connect(journal.path) as conn:conn.execute("UPDATE session_state SET phase='PREPARED'")
    with pytest.raises(ValueError,match='consumed'):journal.claim('a'*64)


def test_corrupt_reservation_fails_closed(journal):
    reservation=journal.reserve('task-one','system','synthetic input',20);journal.settle(reservation[0],5)
    with sqlite3.connect(journal.path) as conn:conn.execute('UPDATE calls SET reserved_output=-5')
    with pytest.raises(ValueError,match='reservation'):journal.reserve('task-two','system','synthetic input',20)


@pytest.mark.parametrize('value',[0,-1,True,1.0])
def test_invalid_session_ceiling_is_not_coerced(tmp_path,value):
    with pytest.raises(ValueError):SessionJournal(tmp_path/'unused',max_calls=value,max_reserved_output=100)
