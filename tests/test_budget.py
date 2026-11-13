"""Application-owned allowances reserve resources before calls and account afterwards."""
import pytest

from adjudicator.contracts.schemas import BudgetCounters
from adjudicator.llm.client import ModelReply
from adjudicator.workflows.budget import BudgetedClient, BudgetExceeded, RunBudget


class Clock:
    value = 0.0
    def __call__(self):
        return self.value


def test_exact_tool_and_replan_limits_reserve_before_dispatch():
    observed=[]
    budget=RunBudget(max_tool_attempts=2,max_replans=1,on_change=observed.append)
    budget.reserve_tool();budget.reserve_tool();budget.reserve_replan()
    assert budget.snapshot().tool_attempts==2 and observed[-1].replans==1
    with pytest.raises(BudgetExceeded) as error:
        budget.reserve_tool()
    assert error.value.reason=='BUDGET_TOOLS_EXHAUSTED'
    assert budget.snapshot().tool_attempts==2
    with pytest.raises(BudgetExceeded) as again:
        budget.reserve_model(100)
    assert again.value.reason==error.value.reason


def test_no_selected_replan_can_use_zero_replan_budget():
    budget=RunBudget(max_replans=0)
    assert budget.reserve_model(20)[0]==20
    with pytest.raises(BudgetExceeded) as error:
        budget.reserve_replan()
    assert error.value.reason=='BUDGET_REPLANS_EXHAUSTED'


def test_model_reservations_charge_actual_usage_and_never_double_count():
    budget=RunBudget(max_tokens=100)
    assert budget.reserve_model(80)[0]==80
    assert budget.reserve_model(80)[0]==20
    with pytest.raises(BudgetExceeded):
        budget.reserve_model(1)
    assert budget.snapshot().tokens_reserved==100
    # Independent budget demonstrates settled usage releases unused output allowance.
    budget=RunBudget(max_tokens=100)
    budget.reserve_model(80);budget.settle_model({'total_tokens':30})
    assert budget.reserve_model(90)[0]==70
    budget.settle_model({'total_tokens':70})
    assert budget.snapshot().tokens_used==100 and budget.snapshot().tokens_reserved==150
    with pytest.raises(BudgetExceeded):
        budget.reserve_model(1)


@pytest.mark.parametrize('usage',[None,{}, {'total_tokens':True},{'total_tokens':-1},{'total_tokens':1.5}])
def test_unknown_usage_closes_further_model_allowance(usage):
    budget=RunBudget(max_tokens=100)
    budget.reserve_model(50);budget.settle_model(usage)
    assert budget.snapshot().tokens_used is None
    assert any('unknown' in note.lower() or 'unavailable' in note.lower() for note in budget.limitations)
    with pytest.raises(BudgetExceeded) as error:
        budget.reserve_model(1)
    assert error.value.reason=='BUDGET_TOKENS_EXHAUSTED'


def test_reported_total_over_limit_is_recorded_and_stops():
    budget=RunBudget(max_tokens=50)
    budget.reserve_model(50)
    with pytest.raises(BudgetExceeded) as error:
        budget.settle_model({'total_tokens':51})
    assert error.value.reason=='BUDGET_TOKENS_EXHAUSTED'
    assert budget.snapshot().tokens_used==51
    assert budget.reason==error.value.reason


def test_monotonic_time_includes_initial_active_work_and_snapshots_are_copies():
    clock=Clock()
    original=BudgetCounters(tool_attempts=2,active_ms=1000,tokens_used=0)
    budget=RunBudget(max_active_seconds=2,counters=original,clock=clock)
    snapshot=budget.snapshot();snapshot.tool_attempts=99
    assert budget.snapshot().tool_attempts==2 and original.tool_attempts==2
    clock.value=0.5
    assert budget.remaining_seconds()==0.5 and budget.snapshot().active_ms==1500
    clock.value=1
    with pytest.raises(BudgetExceeded) as error:
        budget.reserve_tool()
    assert error.value.reason=='BUDGET_TIME_EXHAUSTED' and budget.snapshot().tool_attempts==2


@pytest.mark.parametrize('change',[{'max_tokens':-1},{'max_replans':True},{'max_tool_attempts':-1},
    {'max_active_seconds':0},{'max_active_seconds':float('inf')},{'max_active_seconds':True}])
def test_invalid_limits_rejected(change):
    with pytest.raises(ValueError):
        RunBudget(**change)


@pytest.mark.parametrize('value',[0,-1,True,1.5])
def test_invalid_output_reservation_rejected(value):
    budget=RunBudget()
    with pytest.raises(ValueError):
        budget.reserve_model(value)
    assert budget.snapshot().model_calls==0


def test_seeded_unknown_usage_does_not_fund_more_calls():
    budget=RunBudget(counters=BudgetCounters(model_calls=1,tokens_used=None))
    with pytest.raises(BudgetExceeded):
        budget.reserve_model(1)


def test_wrapper_passes_tight_deadline_and_counts_before_client_call():
    clock=Clock();seen=[]
    budget=RunBudget(max_active_seconds=0.05,max_tokens=25,clock=clock)
    class Client:
        model_id='synthetic'
        def complete(self,system,user,**kwargs):
            assert budget.snapshot().model_calls==1
            seen.append(kwargs)
            return ModelReply(ok=True,model_id=self.model_id,usage={'total_tokens':10})
    wrapper=BudgetedClient(Client(),budget)
    assert wrapper.budget is budget and wrapper.model_id=='synthetic'
    wrapper.complete('system','user',max_output_tokens=100,deadline_s=1)
    assert seen==[{'max_output_tokens':25,'deadline_s':0.05}]
    assert budget.snapshot().tokens_used==10


def test_late_reply_accounts_usage_but_is_not_returned():
    clock=Clock();budget=RunBudget(max_active_seconds=1,clock=clock)
    class Client:
        model_id='late'
        def complete(self,*args,**kwargs):
            clock.value=2
            return ModelReply(ok=True,model_id=self.model_id,content='must ignore',usage={'total_tokens':12})
    with pytest.raises(BudgetExceeded) as error:
        BudgetedClient(Client(),budget).complete('s','u',max_output_tokens=20,deadline_s=1)
    assert error.value.reason=='BUDGET_TIME_EXHAUSTED'
    assert budget.snapshot().tokens_used==12 and budget.snapshot().model_calls==1


def test_transport_exception_accounts_unknown_consumption():
    budget=RunBudget()
    class Client:
        model_id='broken'
        def complete(self,*args,**kwargs):
            raise RuntimeError('synthetic failure')
    with pytest.raises(RuntimeError,match='synthetic failure'):
        BudgetedClient(Client(),budget).complete('s','u',max_output_tokens=20,deadline_s=1)
    assert budget.snapshot().tokens_used is None
    with pytest.raises(BudgetExceeded):
        budget.reserve_model(1)


@pytest.mark.parametrize('deadline',[0,-1,True,float('nan'),float('inf')])
def test_invalid_request_deadline_does_not_reserve(deadline):
    class Client:
        model_id='forbidden'
        def complete(self,*args,**kwargs):
            raise AssertionError('must not call')
    budget=RunBudget()
    with pytest.raises(ValueError):
        BudgetedClient(Client(),budget).complete('s','u',max_output_tokens=20,deadline_s=deadline)
    assert budget.snapshot().model_calls==0


def test_settlement_without_reservation_is_rejected():
    budget=RunBudget()
    with pytest.raises(ValueError,match='no model reservation'):
        budget.settle_model({'total_tokens':1})


def test_zero_token_limit_never_dispatches_client():
    class Client:
        model_id='forbidden'
        def complete(self,*args,**kwargs):
            raise AssertionError('no model call is allowed')
    budget=RunBudget(max_tokens=0)
    with pytest.raises(BudgetExceeded) as error:
        BudgetedClient(Client(),budget).complete('s','u',max_output_tokens=1,deadline_s=1)
    assert error.value.reason=='BUDGET_TOKENS_EXHAUSTED'
    assert budget.snapshot().model_calls==0 and budget.snapshot().tokens_reserved==0


def test_callback_cannot_mutate_owned_budget_state():
    def callback(snapshot):
        snapshot.tool_attempts=99
    budget=RunBudget(on_change=callback)
    budget.reserve_tool()
    assert budget.snapshot().tool_attempts==1


def test_caller_deadline_is_never_enlarged():
    clock=Clock();seen=[]
    class Client:
        model_id='short'
        def complete(self,*args,**kwargs):
            seen.append(kwargs['deadline_s'])
            return ModelReply(ok=False,model_id=self.model_id,usage={'total_tokens':0})
    BudgetedClient(Client(),RunBudget(clock=clock)).complete('s','u',max_output_tokens=2,deadline_s=0.001)
    assert seen==[0.001]
