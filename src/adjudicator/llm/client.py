"""NFR01 course-model adapter. Returns typed replies; never raises transport errors.

Targets the course Portkey gateway (OpenAI-compatible /chat/completions, Bearer key).
"""

import math
import time
from dataclasses import dataclass, field
from typing import Literal, Protocol

import httpx

ErrorKind = Literal["TIMEOUT", "RATE_LIMITED", "UNAVAILABLE", "AUTH", "BAD_REQUEST", "INVALID_RESPONSE"]


@dataclass
class ModelReply:
    ok: bool
    model_id: str
    content: str | None = None
    usage: dict | None = None  # None = endpoint did not report usage
    error_kind: ErrorKind | None = None
    error: str | None = None
    latency_ms: int = 0


class ModelClient(Protocol):
    model_id: str

    def complete(self, system: str, user: str, *, max_output_tokens: int, deadline_s: float) -> ModelReply: ...


class OpenAICompatibleClient:
    def __init__(self, base_url: str, api_key: str, model: str, http: httpx.Client | None = None,
                 reasoning_effort: str | None = None):
        self.reasoning_effort = reasoning_effort
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self.model_id = model
        self._http = http or httpx.Client()

    def complete(self, system: str, user: str, *, max_output_tokens: int, deadline_s: float) -> ModelReply:
        t0 = time.monotonic()
        body = {
            "model": self.model_id,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            # GPT-5 models reject max_tokens and non-default temperature; this cap includes reasoning tokens.
            "max_completion_tokens": max_output_tokens,
        }
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort

        def fail(kind: ErrorKind, msg: str) -> ModelReply:
            return ModelReply(ok=False, model_id=self.model_id, error_kind=kind, error=msg, latency_ms=int((time.monotonic() - t0) * 1000))

        if (isinstance(deadline_s, bool) or not isinstance(deadline_s, (int, float))
                or not math.isfinite(deadline_s) or deadline_s <= 0):
            return fail("TIMEOUT", "model request has no positive finite remaining deadline")
        try:
            r = self._http.post(self._url, json=body, headers=self._headers, timeout=deadline_s)
        except httpx.TimeoutException:
            return fail("TIMEOUT", f"model did not respond within {deadline_s:.1f}s")
        except httpx.HTTPError as e:
            return fail("UNAVAILABLE", f"network error: {type(e).__name__}")
        # Status codes only: response bodies may echo prompt content.
        if r.status_code == 429:
            return fail("RATE_LIMITED", "HTTP 429 rate limit or quota")
        if r.status_code in (401, 403):
            return fail("AUTH", f"HTTP {r.status_code} check COURSE_LLM_API_KEY")
        if 400 <= r.status_code < 500:
            return fail("BAD_REQUEST", f"HTTP {r.status_code}")
        if r.status_code != 200:
            return fail("UNAVAILABLE", f"HTTP {r.status_code}")
        try:
            data = r.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            return fail("INVALID_RESPONSE", "response missing choices[0].message.content")
        return ModelReply(
            ok=True, model_id=data.get("model") or self.model_id, content=content,
            usage=data.get("usage"), latency_ms=int((time.monotonic() - t0) * 1000),
        )


@dataclass
class FakeModelClient:
    """Offline test double. Results from it must never be reported as course-model results."""

    replies: list[ModelReply]
    model_id: str = "fake-model"
    calls: list[dict] = field(default_factory=list)

    def complete(self, system: str, user: str, *, max_output_tokens: int, deadline_s: float) -> ModelReply:
        self.calls.append({"system": system, "user": user, "max_output_tokens": max_output_tokens, "deadline_s": deadline_s})
        return self.replies.pop(0)
