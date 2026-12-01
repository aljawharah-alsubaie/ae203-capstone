"""Check the model grader against labels written by a person: agreement and Cohen's kappa.

    uv run python validate_grader.py

eval/grader_labels.jsonl holds 16 English/Arabic pairs, 8 with the same facts (PASS) and 8 with one fact changed
(FAIL): a number, a reason, a missing route, a claim in one language only, a refund promise. A grader is trusted only
as far as it agrees with these labels; report both numbers in the README.
"""
import json

from notices.config import ROOT, Settings
from notices.grader import grade_bilingual
from notices.llm import Ledger


def kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(k) / n) * (b.count(k) / n) for k in ("PASS", "FAIL"))
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def main() -> None:
    s = Settings.from_env()
    rows = [json.loads(x) for x in (ROOT / "eval" / "grader_labels.jsonl").read_text(encoding="utf-8").splitlines() if x]
    ledger = Ledger()
    labels, verdicts = [], []
    print(f"grader: {s.provider} / {s.model}")
    for r in rows:
        v, why = grade_bilingual(r["text_en"], r["text_ar"], s, ledger)
        labels.append(r["label"])
        verdicts.append(v)
        mark = "✅" if v == r["label"] else "❌"
        print(f"{mark} {r['id']} label {r['label']} grader {v}  ({r['why']}; grader: {why[:60]})")
    agree = sum(x == y for x, y in zip(labels, verdicts)) / len(rows)
    print(f"\nagreement {agree:.2f}, Cohen's kappa {kappa(labels, verdicts):.2f}, {ledger.calls} calls, "
          f"{ledger.input_tokens} input and {ledger.output_tokens} output tokens")
    if s.provider == "scripted":
        print("NOTE: scripted stand-in: it compares numbers and route ids only, so it misses changed reasons and "
              "claims in one language. Run this with a real model for the README.")


if __name__ == "__main__":
    main()
