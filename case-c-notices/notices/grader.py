"""A model-graded check: do the English and the Arabic texts of a notice say the same thing?

The code checks compare numbers and route ids. They cannot see a changed reason ("weather" in English, "signal fault"
in Arabic) or a sentence that is only in one language. A model can; but a model grader must itself be checked against
labels a person wrote (validate_grader.py), and its agreement reported.
"""
from __future__ import annotations

import json

from .assistant import parse_json
from .config import Settings
from .llm import Ledger, complete

GRADER_SYSTEM = """You are a strict grader of bilingual service notices.
Decide whether the ENGLISH and the ARABIC texts give the same facts: the same routes, the same numbers, the same
reasons, the same advice. Wording may differ; facts may not. A fact present in only one language is a FAIL.
Reply with one JSON object: {"verdict": "PASS" or "FAIL", "reason": "one short sentence"}"""


def grade_bilingual(text_en: str, text_ar: str, settings: Settings, ledger: Ledger) -> tuple[str, str]:
    msgs = [{"role": "system", "content": GRADER_SYSTEM},
            {"role": "user", "content": f"ENGLISH: {text_en}\nARABIC: {text_ar}"}]
    reply = complete(msgs, settings, ledger, json_mode=True, name="grade-bilingual")
    try:
        out = parse_json(reply.content or "")
        verdict = str(out.get("verdict", "")).upper()
        return ("PASS" if verdict == "PASS" else "FAIL"), str(out.get("reason", ""))
    except (ValueError, json.JSONDecodeError):
        return "FAIL", "the grader's reply was not JSON"
