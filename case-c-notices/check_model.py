"""Check the model before a full evaluation: one notice, and what the model actually replied.

    uv run python check_model.py

Prints the provider and model, every model call's reply (first characters), why it stopped (finish_reason) and the
tokens used. If the notice comes from the template, the reason is printed. Costs one request.
"""
from notices import llm
from notices.assistant import NoticeAssistant
from notices.config import Settings

replies = []
_real = llm.complete


def spy(messages, settings, ledger, **kw):
    msg = _real(messages, settings, ledger, **kw)
    calls = len(msg.tool_calls or []) if getattr(msg, "tool_calls", None) else 0
    replies.append((kw.get("name", "call"), llm.last_finish[0], calls, (msg.content or "")[:300]))
    return msg


def main() -> None:
    import notices.assistant as A

    A.complete = spy
    s = Settings.from_env()
    print(f"provider {s.provider} | model {s.model} | max_tokens {s.max_tokens}")
    bot = NoticeAssistant(s)
    n = bot.draft("2026-11-01")
    for name, finish, calls, text in replies:
        print(f"\n--- {name} | finish_reason={finish} | tool calls={calls}\n{text!r}")
    L = bot.total
    print(f"\nsource: {n.source} | attempts: {n.attempts} | model calls: {L.calls} | "
          f"tokens in {L.input_tokens}, out {L.output_tokens}")
    if n.source != "model":
        print("first failures:", n.checks_failed_before_repair[:3])
    else:
        print("OK: the model wrote a notice that passed every check.\n")
        print(n.text_ar)


if __name__ == "__main__":
    main()
