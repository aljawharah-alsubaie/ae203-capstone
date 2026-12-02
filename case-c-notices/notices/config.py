"""Settings, read from the environment (and from .env when python-dotenv is installed).

Nothing is hard-coded: the provider, the model, the prices, the timeouts and the limits all come from here, so the
same code runs on OpenRouter, on a local server (Ollama, llama.cpp) or on the offline scripted stand-in.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:  # optional
    pass

PROVIDERS = {
    # name: (base URL, env var holding the key, default model)
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "google/gemma-4-31b-it:free"),
    "local": (os.getenv("LOCAL_BASE_URL", "http://127.0.0.1:11434/v1"), "LOCAL_API_KEY", "qwen3:8b"),
    "scripted": (None, None, "scripted-stand-in"),
}


def _f(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


@dataclass
class Settings:
    provider: str = ""
    model: str = ""
    status_timeout: float = 3.0          # seconds before a trip-status call counts as failed (B33 answers in 2 s)
    tool_mode: str = "model"             # "model": the model calls the tools; "code": code fetches every route
    repairs: int = 2                     # how many times a failing notice goes back to the model with its errors
    retrieve_min_score: float = 8.0      # BM25 score under which a policy passage is not given to the model
    max_tokens: int = 4000               # cap on the output of one model call
    price_in: float = 0.0                # USD per million input tokens (free models: 0)
    price_out: float = 0.0               # USD per million output tokens
    cost_limit_per_1000: float = 5.0     # USD per 1,000 requests; above it a request uses the template fallback
    log_path: Path = field(default_factory=lambda: ROOT / "logs" / "requests.jsonl")

    @classmethod
    def from_env(cls) -> "Settings":
        provider = os.getenv("LLM_PROVIDER") or ("openrouter" if os.getenv("OPENROUTER_API_KEY") else "scripted")
        return cls(
            provider=provider,
            model=os.getenv("LLM_MODEL") or PROVIDERS[provider][2],
            status_timeout=_f("STATUS_TIMEOUT", 3.0),
            tool_mode=os.getenv("TOOL_MODE", "model"),
            repairs=int(os.getenv("NOTICE_REPAIRS", "2")),
            retrieve_min_score=_f("RETRIEVE_MIN_SCORE", 8.0),
            max_tokens=int(os.getenv("MAX_TOKENS") or "4000"),
            price_in=_f("PRICE_IN_PER_M", 0.0),
            price_out=_f("PRICE_OUT_PER_M", 0.0),
            cost_limit_per_1000=_f("COST_LIMIT_PER_1000", 5.0),
            log_path=Path(os.getenv("LOG_PATH", str(ROOT / "logs" / "requests.jsonl"))),
        )
