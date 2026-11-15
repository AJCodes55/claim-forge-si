"""Trusted execution transitions; triage outcomes remain separate from lifecycle state."""
from adjudicator.contracts.enums import ExecutionState
from adjudicator.contracts.schemas import CaseState

# Intake amendments reopen confirmation/validation without resuming an obsolete run.
ALLOWED_TRANSITIONS = {
    ExecutionState.RECEIVED: frozenset({ExecutionState.VALIDATED, ExecutionState.AWAITING_INPUT_CONFIRMATION,
                                       ExecutionState.FAILED, ExecutionState.CANCELLED}),
    ExecutionState.AWAITING_INPUT_CONFIRMATION: frozenset({ExecutionState.AWAITING_INPUT_CONFIRMATION,
        ExecutionState.VALIDATED, ExecutionState.FAILED, ExecutionState.CANCELLED}),
    ExecutionState.VALIDATED: frozenset({ExecutionState.VALIDATED, ExecutionState.INVESTIGATING,
        ExecutionState.AWAITING_INPUT_CONFIRMATION, ExecutionState.FAILED, ExecutionState.CANCELLED}),
    ExecutionState.INVESTIGATING: frozenset({ExecutionState.AWAITING_REVIEW, ExecutionState.FAILED, ExecutionState.CANCELLED}),
    ExecutionState.AWAITING_REVIEW: frozenset({ExecutionState.COMPLETED, ExecutionState.INVESTIGATING,
        ExecutionState.AWAITING_INPUT_CONFIRMATION, ExecutionState.VALIDATED, ExecutionState.FAILED, ExecutionState.CANCELLED}),
    ExecutionState.COMPLETED: frozenset({ExecutionState.AWAITING_INPUT_CONFIRMATION, ExecutionState.VALIDATED}),
    ExecutionState.FAILED: frozenset({ExecutionState.AWAITING_INPUT_CONFIRMATION, ExecutionState.VALIDATED}),
    ExecutionState.CANCELLED: frozenset(),
}


def transition(case: CaseState, target: ExecutionState, *, recovering: bool = False, **updates) -> CaseState:
    """Validate one application-selected transition without changing the original or its version implicitly."""
    target = ExecutionState(target)
    # The explicit recovery service validates a durable run/fence before opting
    # into FAILED -> INVESTIGATING. Ordinary starts/reviews retain the old table.
    recovery_transition = recovering is True and case.execution_state == ExecutionState.FAILED and target == ExecutionState.INVESTIGATING
    if (target not in ALLOWED_TRANSITIONS[case.execution_state] and not recovery_transition) or "execution_state" in updates:
        raise ValueError(f"execution transition {case.execution_state} -> {target} is not allowed")
    candidate = {**case.model_dump(), **updates, "execution_state": target}
    if target in {ExecutionState.INVESTIGATING, ExecutionState.AWAITING_REVIEW, ExecutionState.COMPLETED}:
        if candidate["confirmed_invoice_version"] is None:
            raise ValueError("a confirmed invoice is required for investigation")
        if not candidate["run_id"] or candidate["workflow_mode"] is None:
            raise ValueError("investigation requires run identity and workflow mode")
    return CaseState.model_validate(candidate)
