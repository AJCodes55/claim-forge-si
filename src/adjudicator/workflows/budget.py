"""One application-owned allowance for active work, calls and model output reservations."""
import math
import time
from contextlib import contextmanager
from collections.abc import Callable

from adjudicator.contracts.enums import StopReason
from adjudicator.contracts.schemas import BudgetCounters
from adjudicator.llm.client import ModelClient, ModelReply

LIMITATIONS = (
    'Model output reservations and request caps do not guarantee a total-token ceiling; '
    'input tokens and endpoint accounting remain outside the output cap.'
)
UNKNOWN_USAGE = 'Model usage is unknown or unavailable; no further model allowance can be verified.'


class BudgetExceeded(Exception):
    def __init__(self, reason: StopReason):
        self.reason = StopReason(reason)
        super().__init__(f'Investigation budget exhausted: {self.reason.value}')


class RunBudget:
    """Reserve before dispatch; publish fresh counters without changing lifecycle versions."""
    def __init__(self, *, max_replans: int = 2, max_tool_attempts: int = 8,
                 max_active_seconds: float = 120, max_tokens: int = 36000,
                 counters: BudgetCounters | None = None,
                 on_change: Callable[[BudgetCounters], None] | None = None,
                 clock: Callable[[], float] = time.monotonic):
        for value in (max_replans, max_tool_attempts, max_tokens):
            if type(value) is not int or value < 0:
                raise ValueError('budget count limits must be nonnegative integers')
        if (type(max_active_seconds) not in (int, float) or not math.isfinite(max_active_seconds)
                or max_active_seconds <= 0):
            raise ValueError('active budget must be positive finite seconds')
        initial = BudgetCounters.model_validate(counters.model_dump()) if counters is not None else BudgetCounters(tokens_used=0)
        if initial.model_calls == 0 and initial.tokens_used is None:
            initial = initial.model_copy(update={'tokens_used': 0})
        self.max_replans, self.max_tool_attempts = max_replans, max_tool_attempts
        self.max_active_seconds, self.max_tokens = max_active_seconds, max_tokens
        self._clock, self._started, self._initial_ms = clock, clock(), initial.active_ms
        self._counters, self._on_change = initial, on_change
        self._pending: tuple[int, ...] = ()
        self._unknown_usage = initial.model_calls > 0 and initial.tokens_used is None
        self.reason: StopReason | None = None

    @property
    def limitations(self) -> list[str]:
        return [LIMITATIONS, *([UNKNOWN_USAGE] if self._unknown_usage else [])]

    def snapshot(self) -> BudgetCounters:
        elapsed_ms = max(0, int((self._clock() - self._started) * 1000))
        return self._counters.model_copy(update={'active_ms': self._initial_ms + elapsed_ms})

    def remaining_seconds(self) -> float:
        return max(0.0, self.max_active_seconds - self._initial_ms / 1000 - max(0, self._clock() - self._started))

    def _publish(self) -> None:
        if self._on_change is not None:
            self._on_change(self.snapshot())

    def checkpoint(self) -> None:
        """Publish counters without a time check; the service callback rejects a cancelled run."""
        self._publish()

    def can_reserve_tool(self) -> bool:
        """Non-raising probe used for optional retries, so a denied retry does not stop the whole run."""
        return self.reason is None and self._counters.tool_attempts < self.max_tool_attempts and self.remaining_seconds() > 0

    def _exhaust(self, reason: StopReason) -> None:
        self.reason = self.reason or reason
        self._publish()
        raise BudgetExceeded(self.reason)

    def check_time(self) -> None:
        if self.reason is not None:
            raise BudgetExceeded(self.reason)
        if self.remaining_seconds() <= 0:
            self._exhaust(StopReason.BUDGET_TIME_EXHAUSTED)
        self._publish()

    def reserve_tool(self) -> None:
        self.check_time()
        if self._counters.tool_attempts >= self.max_tool_attempts:
            self._exhaust(StopReason.BUDGET_TOOLS_EXHAUSTED)
        self._counters = self._counters.model_copy(update={'tool_attempts': self._counters.tool_attempts + 1})
        self._publish()

    def reserve_replan(self) -> None:
        self.check_time()
        if self._counters.replans >= self.max_replans:
            self._exhaust(StopReason.BUDGET_REPLANS_EXHAUSTED)
        self._counters = self._counters.model_copy(update={'replans': self._counters.replans + 1})
        self._publish()

    def reserve_model(self, requested_output: int) -> tuple[int, float]:
        if type(requested_output) is not int or requested_output <= 0:
            raise ValueError('requested model output must be a positive integer')
        self.check_time()
        available = self.max_tokens - (self._counters.tokens_used or 0) - sum(self._pending)
        if self._unknown_usage or available <= 0:
            self._exhaust(StopReason.BUDGET_TOKENS_EXHAUSTED)
        cap = min(requested_output, available)
        self._pending = (*self._pending, cap)
        self._counters = self._counters.model_copy(update={
            'model_calls': self._counters.model_calls + 1,
            'tokens_reserved': self._counters.tokens_reserved + cap})
        self._publish()
        return cap, self.remaining_seconds()

    def settle_model(self, usage: dict | None) -> None:
        if not self._pending:
            raise ValueError('no model reservation is pending')
        self._pending = self._pending[1:]
        used = usage.get('total_tokens') if isinstance(usage, dict) else None
        if type(used) is not int or used < 0:
            self._unknown_usage = True
        total = None if self._unknown_usage else (self._counters.tokens_used or 0) + used
        self._counters = self._counters.model_copy(update={'tokens_used': total})
        self._publish()
        if total is not None and total > self.max_tokens:
            self._exhaust(StopReason.BUDGET_TOKENS_EXHAUSTED)
        self.check_time()


    def start_model(self, system, user, deadline_s):
        """Standalone engine callers have no persistent execution session."""
        return None

    def finish_model(self, reply):
        self.settle_model(reply.usage if reply is not None else None)

    def start_tool(self, operation, deadline_s, request=None):
        return None

    @contextmanager
    def tool_completion(self, call_id):
        yield None


class BudgetedClient:
    """Apply the same allowance to recommendation and optional verifier clients."""
    def __init__(self, client: ModelClient, budget: RunBudget):
        self.client, self.budget = client, budget

    @property
    def model_id(self) -> str:
        return self.client.model_id

    def complete(self, system: str, user: str, *, max_output_tokens: int, deadline_s: float) -> ModelReply:
        if (type(deadline_s) not in (int, float) or not math.isfinite(deadline_s) or deadline_s <= 0):
            raise ValueError('model deadline must be positive finite seconds')
        cap, remaining = self.budget.reserve_model(max_output_tokens)
        self.budget.check_time()
        effective = min(deadline_s, remaining, self.budget.remaining_seconds())
        self.budget.start_model(system, user, effective)
        try:
            reply = self.client.complete(system, user, max_output_tokens=cap, deadline_s=effective)
        except Exception:
            # Unknown transport consumption closes later model allowance; no exception is silently retried.
            self.budget.finish_model(None)
            raise
        self.budget.finish_model(reply)
        return reply
