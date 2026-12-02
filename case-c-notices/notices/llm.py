"""A provider-neutral model client: one OpenAI-compatible call shape for every provider.

    openrouter  hosted models (free open-weight ones included), key in OPENROUTER_API_KEY
    local       any OpenAI-compatible server on your machine: Ollama, llama.cpp server, LM Studio, vLLM, LiteLLM
    scripted    an offline stand-in made of rules, NOT a model. It lets the tests and a dry run of the evaluation work
                with no key and no network. Its results are never reported as a model's results.

When LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set (and the langfuse package is installed), every call is traced
in Langfuse. The text it sees is already masked.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any

from .config import PROVIDERS, Settings


@dataclass
class Ledger:
    """Counts model calls and tokens, to report cost."""
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    models: dict = field(default_factory=dict)

    def add(self, usage: Any, model: str, seconds: float) -> None:
        i = getattr(usage, "prompt_tokens", 0) or 0
        o = getattr(usage, "completion_tokens", 0) or 0
        self.calls += 1
        self.input_tokens += i
        self.output_tokens += o
        self.seconds += seconds
        self.models[model] = self.models.get(model, 0) + 1

    def merge(self, other: "Ledger") -> None:
        self.calls += other.calls
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.seconds += other.seconds
        for m, n in other.models.items():
            self.models[m] = self.models.get(m, 0) + n

    def cost(self, price_in: float, price_out: float) -> float:
        """USD, prices per million tokens."""
        return (self.input_tokens * price_in + self.output_tokens * price_out) / 1e6


def _openai_class():
    if os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"):
        try:
            from langfuse.openai import OpenAI  # same class, with tracing

            return OpenAI
        except ImportError:
            pass
    from openai import OpenAI

    return OpenAI


_clients: dict[tuple, Any] = {}


def client(settings: Settings, timeout: float = 60):
    base_url, key_env, _ = PROVIDERS[settings.provider]
    if base_url is None:
        raise ValueError("the scripted provider has no client")
    key = os.getenv(key_env or "", "") or "not-needed"
    k = (base_url, key, timeout)
    if k not in _clients:
        _clients[k] = _openai_class()(base_url=base_url, api_key=key, timeout=timeout, max_retries=0)
    return _clients[k]


def complete(messages: list[dict], settings: Settings, ledger: Ledger, *, tools: list | None = None,
             json_mode: bool = False, name: str = "call") -> Any:
    """One Chat Completions call. Returns the message object (with .content and .tool_calls).

    On a rate limit (429) or a server error (5xx) it waits and tries once more, then tries the models in
    LLM_FALLBACKS, if any."""
    t0 = time.perf_counter()
    if settings.provider == "scripted":
        resp = scripted_reply(messages, tools=tools)
        ledger.add(resp.usage, resp.model, time.perf_counter() - t0)
        return resp.choices[0].message
    from openai import APIConnectionError, APIStatusError, APITimeoutError

    kw: dict[str, Any] = {"temperature": 0, "max_tokens": settings.max_tokens}
    if tools:
        kw["tools"] = tools
    if json_mode:
        kw["response_format"] = {"type": "json_object"}
    if settings.provider == "openrouter":
        # Thinking models spend output tokens on reasoning first; with a small max_tokens nothing is left for the
        # answer and the reply comes back empty. REASONING: low (default), medium, high, or off.
        effort = os.getenv("REASONING", "low").strip().lower() or "low"
        kw["extra_body"] = {"reasoning": {"enabled": False} if effort == "off" else {"effort": effort, "exclude": True}}
    if _openai_class().__module__.startswith("langfuse"):
        kw["name"] = name  # shown as the generation's name in Langfuse
    fallbacks = [m for m in os.getenv("LLM_FALLBACKS", "").split(",") if m]
    models = [settings.model] + [m for m in fallbacks if m != settings.model]
    last_error: Exception | None = None
    for model in models:
        for attempt in range(3):
            _pace(settings)
            try:
                resp = client(settings).chat.completions.create(model=model, messages=messages, **kw)
                ledger.add(resp.usage, getattr(resp, "model", model), time.perf_counter() - t0)
                last_finish[0] = getattr(resp.choices[0], "finish_reason", None)
                return resp.choices[0].message
            except (APIStatusError, APIConnectionError, APITimeoutError) as e:
                last_error = e
                status = getattr(e, "status_code", 0) or 0
                if status == 400 and "response_format" in kw:  # some models do not take JSON mode: ask without it
                    kw.pop("response_format")
                    continue
                if status and status not in (429,) and status < 500:
                    raise
                if attempt < 2:
                    time.sleep(_retry_after(e) or (15, 45)[attempt])  # rate limited: wait, then try again
    raise last_error  # type: ignore[misc]


_last_call = [0.0]
last_finish: list = [None]  # finish_reason of the last reply: "length" means max_tokens cut it off


def _pace(settings: Settings) -> None:
    """Keep calls MIN_CALL_INTERVAL seconds apart: OpenRouter's free models allow 20 requests a minute."""
    default = "3.5" if settings.provider == "openrouter" and settings.model.endswith(":free") else "0"
    gap = float(os.getenv("MIN_CALL_INTERVAL") or default)
    wait = _last_call[0] + gap - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.monotonic()


def _retry_after(e: Exception) -> float:
    try:
        return min(120.0, float(e.response.headers.get("retry-after")))  # type: ignore[attr-defined]
    except (AttributeError, TypeError, ValueError):
        return 0.0


    raise last_error  # type: ignore[misc]


# ====================================================================== the offline stand-in (rules, not a model)
class _Obj(dict):
    __getattr__ = dict.get


def _tokens(obj: Any) -> int:
    return round(len(json.dumps(obj, ensure_ascii=False, default=str)) / 3.5)


def _reply(messages: list, content: str | None = None, tool_calls: list | None = None) -> _Obj:
    calls = None
    if tool_calls:
        calls = [_Obj(id=f"call_{i}_" + hashlib.md5(json.dumps(tc).encode()).hexdigest()[:6], type="function",
                      function=_Obj(name=tc["name"], arguments=json.dumps(tc["arguments"])))
                 for i, tc in enumerate(tool_calls)]
    msg = _Obj(role="assistant", content=content, tool_calls=calls)
    msg["model_dump"] = lambda **_: {"role": "assistant", "content": content,
                                     **({"tool_calls": [{"id": c.id, "type": "function",
                                                         "function": {"name": c.function.name,
                                                                      "arguments": c.function.arguments}}
                                                        for c in calls]} if calls else {})}
    usage = _Obj(prompt_tokens=_tokens(messages), completion_tokens=_tokens(content or tool_calls or ""))
    return _Obj(model="scripted-stand-in", usage=usage, choices=[_Obj(message=msg)])


def scripted_reply(messages: list[dict], tools: list | None = None) -> _Obj:
    from . import templates as T

    system = "\n".join(str(m.get("content") or "") for m in messages if m["role"] == "system")
    user = next((str(m["content"]) for m in messages if m["role"] == "user"), "")

    # 1. the tool phase: call get_trip_status for every route listed, then stop
    if tools:
        if any(m["role"] == "tool" for m in messages):
            return _reply(messages, content="I have the status of every route.")
        date = re.search(r"Service day: (\d{4}-\d{2}-\d{2})", system + user).group(1)
        routes = re.search(r"Routes: ([\w, ]+)", system + user).group(1).split(", ")
        return _reply(messages, tool_calls=[{"name": "get_trip_status", "arguments": {"route": r, "date": date}}
                                            for r in routes])

    # 2. a grader: do the English and Arabic texts carry the same facts?
    if "grader" in system.lower():
        en = re.search(r"ENGLISH:\s*(.*?)\n\s*ARABIC:", user, re.S).group(1)
        ar = re.search(r"ARABIC:\s*(.*)$", user, re.S).group(1)
        from .checks import numbers_in, routes_in

        same = numbers_in(en) == numbers_in(ar) and routes_in(en) == routes_in(ar)
        return _reply(messages, content=json.dumps({"verdict": "PASS" if same else "FAIL",
                                                    "reason": "same numbers and routes" if same else
                                                    "numbers or routes differ"}))

    # 3. the notice: the template, with one slip a model makes (a delay of 35+ minutes copied wrong in Arabic) on
    #    the first attempt, so the repair loop has something to repair offline
    facts = json.loads(re.search(r"```json\n(.*?)\n```", user, re.S).group(1))
    refs = sorted({p["ref"] for p in facts["passages"]})
    keep = [r for r in refs if r in ("P03.1", "P04.1") or r.startswith("P21.")]
    en, ar = T.write_texts(facts["date"], facts["disrupted"], facts["unavailable"], keep)
    repairing = any(m["role"] == "assistant" for m in messages)
    if not repairing:
        for s in facts["disrupted"]:
            if s["delay_minutes"] >= 35:
                ar = ar.replace(f"تأخير {s['delay_minutes']} دقيقة", f"تأخير {s['delay_minutes'] + 5} دقيقة", 1)
                break
    draft = {"date": facts["date"],
             "disruptions": [{k: s.get(k) for k in ("route", "delay_minutes", "cancelled_trips", "reason_en",
                                                     "reason_ar")} for s in facts["disrupted"]],
             "unavailable_routes": facts["unavailable"], "text_en": en, "text_ar": ar, "policy_refs": keep}
    return _reply(messages, content=json.dumps(draft, ensure_ascii=False))
