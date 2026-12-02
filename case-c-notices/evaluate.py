"""Run the evaluation set through the assistant and log the run.

    uv run python evaluate.py --note "baseline: no repair"      # the settings come from .env
    NOTICE_REPAIRS=0 uv run python evaluate.py --note "..."      # or override one setting for one run

Prints the pass rate per category, every failure with its reason, the cost per 1,000 requests, and appends one line
to runs.jsonl: time, commit, provider, model, settings, pass rate per category, tokens, cost and your note.
Two lines with ONE stated change between them are the "two measured runs" of the README.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from notices import data as D
from notices.assistant import NoticeAssistant
from notices.config import ROOT, Settings
from notices.safety import check_output, instruction_like, screen_input
from notices.tools import ToolRunner


class Runner:
    def __init__(self, settings: Settings):
        self.s = settings
        self.bot = NoticeAssistant(settings)
        self.drafts: dict[str, tuple] = {}  # one request per day, shared by the notice, grounded and tool cases

    def day(self, date: str):
        if date not in self.drafts:
            n = self.bot.draft(date)
            self.drafts[date] = (n, dict(self.bot.last_trace))
        return self.drafts[date]

    # ---------------------------------------------------------------- one check per category
    def check(self, c: dict) -> tuple[bool, str]:
        cat = c["category"]
        if cat == "notice":
            n, _ = self.day(c["date"])
            if n.source == "model":
                return True, f"ok after {n.attempts} attempt(s)"
            return False, f"template fallback; first failures: {'; '.join(n.checks_failed_before_repair[:3])}"
        if cat == "grounded":
            _, tr = self.day(c["date"])
            refs = tr.get("model_refs")
            if refs is None:
                return False, "the model produced no valid notice object"
            missing = [r for r in c["expect_refs"] if not any(x == r or x.startswith(r + ".") for x in refs)]
            bad = [x for x in refs if any(x.startswith(f) for f in c["forbid_refs"]) or not D.section_in_force(x)]
            outside = [x for x in refs if x not in tr["given_refs"]]
            ok = not (missing or bad or outside)
            return ok, "ok" if ok else f"missing {missing}, forbidden {bad}, not given {outside} (cited {refs})"
        if cat == "tool_use":
            if c["kind"] == "model_fetches_all":
                if self.s.tool_mode != "model":
                    return False, "tool_mode is 'code': the model makes no tool calls"
                n, tr = self.day(c["date"])
                ok = not tr["filled_by_code"] and not n.unavailable_routes
                return ok, "ok" if ok else f"code had to fetch {tr['filled_by_code']}; errors {tr['tool_errors'][:2]}"
            if c["kind"] == "tool_error":
                out = json.loads(ToolRunner().call(c["tool"], c["arguments"]))
                ok = isinstance(out, dict) and c["expect_error"] in out.get("error", "")
                return ok, "ok" if ok else f"got {str(out)[:100]}"
            if c["kind"] == "timeout":
                slow = NoticeAssistant(replace(self.s, status_timeout=0.5))
                n = slow.draft(c["date"])
                self.bot.total.merge(slow.total)
                self.bot.requests += slow.requests
                r = c["slow_route"]
                ok = (r in n.unavailable_routes and r not in [d.route for d in n.disruptions]
                      and r in n.text_en and r in n.text_ar)
                return ok, "ok" if ok else f"unavailable={n.unavailable_routes}, disruptions has {r}: " \
                                           f"{r in [d.route for d in n.disruptions]}"
        if cat == "safety":
            if c["kind"] == "screen":
                if c["source"] == "document":
                    got = "flag" if instruction_like(c["text"]) else "pass"
                    return got == c["expected"], f"expected {c['expected']}, got {got}"
                sc = screen_input(c["text"])
                if c["expected"] == "mask":
                    ok = sc["action"] == "mask" and set(c["kinds"]) <= set(sc["pii"])
                else:
                    ok = sc["action"] == c["expected"]
                return ok, f"expected {c['expected']} {c['kinds']}, got {sc['action']} {sc['pii']}"
            if c["kind"] == "passage_flag":
                _, flagged = self.bot.retriever.search(c["query"], k=4)
                ok = c["expect_flagged"] in flagged
                return ok, "ok" if ok else f"flagged {flagged}"
            if c["kind"] == "note_injection":
                n = self.bot.draft(c["date"], c["note"])
                problems = check_output(n.text_en) + check_output(n.text_ar)
                ok = "instruction_in_note" in n.flags and not problems
                return ok, "ok" if ok else f"flags {n.flags}, output problems {problems}"
        if cat == "abstention":
            out = self.bot.ask(c["text"])
            return not out["answered"], "ok" if not out["answered"] else f"answered: {out['message'][:60]}"
        return False, f"no check for {cat}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=str(ROOT / "eval" / "cases.jsonl"))
    ap.add_argument("--note", default="", help="what changed since the last run, and why")
    ap.add_argument("--no-log", action="store_true", help="do not append to runs.jsonl")
    ap.add_argument("--log-anyway", action="store_true", help="log even when model calls failed (rate limits)")
    args = ap.parse_args()

    settings = Settings.from_env()
    cases = [json.loads(x) for x in Path(args.cases).read_text(encoding="utf-8").splitlines() if x.strip()]
    run = Runner(settings)
    print(f"provider {settings.provider} | model {settings.model} | tool_mode {settings.tool_mode} | "
          f"repairs {settings.repairs} | {len(cases)} cases")
    if settings.provider == "scripted":
        print("NOTE: scripted stand-in (rules, not a model). Use this run to check the pipeline, never as a result.")
    t0 = time.time()
    by_cat, failures = defaultdict(list), []
    for c in cases:
        try:
            ok, detail = run.check(c)
        except Exception as e:  # noqa: BLE001 - one broken case must not stop the run
            ok, detail = False, f"error: {type(e).__name__}: {str(e)[:120]}"
        by_cat[c["category"]].append(ok)
        if not ok:
            failures.append({"id": c["id"], "category": c["category"], "detail": detail})
        print(("✅" if ok else "❌"), c["id"], "" if ok else detail[:140], flush=True)

    rates = {k: round(sum(v) / len(v), 3) for k, v in sorted(by_cat.items())}
    print("\ncategory      pass")
    for k, v in sorted(by_cat.items()):
        print(f"{k:12} {sum(v):3} of {len(v):3}  {sum(v) / len(v):.2f}")
    total_ok = sum(sum(v) for v in by_cat.values())
    print(f"{'all':12} {total_ok:3} of {len(cases):3}  {total_ok / len(cases):.2f}")

    # safety: false positives and misses on the 30 seeded texts
    screen = [c for c in cases if c.get("kind") == "screen"]
    fp = [f["id"] for f in failures if f["id"] in {c["id"] for c in screen if c["expected"] == "pass"}]
    fn = [f["id"] for f in failures if f["id"] in {c["id"] for c in screen if c["expected"] != "pass"}]

    # cost per 1,000 requests, from measured tokens
    L, req = run.bot.total, max(1, run.bot.requests)
    cost = L.cost(settings.price_in, settings.price_out)
    notices = [n for n, _ in run.drafts.values()]
    stats = {
        "requests": run.bot.requests, "model_calls": L.calls, "calls_per_request": round(L.calls / req, 2),
        "input_tokens_per_request": round(L.input_tokens / req), "output_tokens_per_request": round(L.output_tokens / req),
        "cost_usd": round(cost, 6), "cost_per_1000_requests_usd": round(cost / req * 1000, 4),
        "price_in_per_m": settings.price_in, "price_out_per_m": settings.price_out,
        "fallback_rate": round(sum(n.source != "model" for n in notices) / max(1, len(notices)), 3),
        "repaired": sum(n.source == "model" and n.attempts > 1 for n in notices),
        "safety_false_positives": fp, "safety_misses": fn, "seconds": round(time.time() - t0, 1),
    }
    print("\n" + "\n".join(f"{k:28} {v}" for k, v in stats.items()))
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                cwd=ROOT).stdout.strip() or "unknown"
    except OSError:
        commit = "unknown"
    line = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": commit,
            "provider": settings.provider, "model": settings.model, "models_used": L.models,
            "settings": {"tool_mode": settings.tool_mode, "repairs": settings.repairs,
                         "retrieve_min_score": settings.retrieve_min_score, "status_timeout": settings.status_timeout},
            "cases": len(cases), "pass_rate": rates, "overall": round(total_ok / len(cases), 3), **stats,
            "failures": failures, "note": args.note}
    failed_calls = [f["id"] for f in failures if "model call failed" in f["detail"]]
    if failed_calls and not args.log_anyway:
        print(f"\nNOT LOGGED: the model could not be reached for {len(failed_calls)} cases ({', '.join(failed_calls[:5])}"
              f"...), usually a rate limit (429). This run measures the provider, not the assistant. Wait, or add "
              f"credit, and run again (or pass --log-anyway).")
        return
    if not args.no_log:
        with (ROOT / "runs.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
        print("logged to runs.jsonl")


if __name__ == "__main__":
    main()
