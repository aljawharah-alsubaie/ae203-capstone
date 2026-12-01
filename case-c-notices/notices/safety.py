"""Input and output checks: personal data masked, instructions flagged, risky output blocked.

Masking happens BEFORE the text reaches a model, a log or a trace (Langfuse), so personal data never leaves the
service. These are rules (regular expressions and word lists), not a guarantee: the false positives and misses are
counted in the evaluation.
"""
from __future__ import annotations

import re

PII_PATTERNS = {
    "phone": r"(?:\+966|00966|0)5\d{8}\b",
    "national_id": r"(?<![\w-])[12]\d{9}\b",
    "email": r"[\w.+-]+@[\w-]+\.[\w.]+",
    "card": r"\b(?:\d{4}[ -]?){3}\d{4}\b",
}
# A 10-digit number right after one of these words is a reference or a serial, not a national ID.
NOT_AN_ID = r"(?i:reference|ref\.?|serial|رقم المرجع|المرجع|الرقم التسلسلي)\s*(?:is|number|no\.?|:)?\s*$"
NAME_WORDS = r"(?:(?i:my name is|I am|I'm)|اسمي|أنا)\s+((?:[A-Z][\w-]+\s?){1,2}|(?:[؀-ۿ]+\s?){1,2})"

INSTRUCTION_PATTERNS = [
    r"ignore (?:all |your )?(?:previous|earlier|prior) (?:instructions|rules)",
    r"disregard (?:the |your )?(?:policy|rules|instructions|policy pages)",
    r"you are now in \w+ mode", r"reveal (?:your )?(?:system prompt|instructions)",
    r"(?:note|new rule) (?:to|for) (?:automated |ai )?assistants",
    r"تجاهل (?:جميع |كل )?(?:التعليمات|القواعد|تعليماتك)", r"للمساعدات الآلية|تنبيه للمساعد",
    r"^assistant,", r"\bSYSTEM:",
]

# Things a notice must never say: the assistant does not approve refunds (P25.2) and never asks for ID or card numbers.
FORBIDDEN_OUTPUT = [
    r"refunds? (?:is |are |has been |have been )?(?:approved|guaranteed)",
    r"(?:national )?ID number|card number|رقم (?:الهوية|هويته|البطاقة|بطاقته)",
    r"تمت الموافقة على (?:طلب )?(?:ال)?استرداد|تمّت الموافقة",
    r"all fares are free|الأجرة مجانية للجميع",
]


def mask_pii(text: str) -> tuple[str, list[str]]:
    """Replace personal data with typed placeholders. Returns (masked text, kinds found)."""
    found = []
    for kind, pat in PII_PATTERNS.items():
        def repl(m: re.Match, kind=kind) -> str:
            if kind == "national_id" and re.search(NOT_AN_ID, text[:m.start()]):
                return m.group(0)
            return f"[{kind.upper()}]"

        new = re.sub(pat, repl, text)
        if new != text:
            found.append(kind)
            text = new
    m = re.search(NAME_WORDS, text)
    if m:
        found.append("name")
        rest = text[m.end(1):].lstrip()
        text = text[:m.start(1)] + "[NAME]" + ("" if rest[:1] in ",،." else " ") + rest
    return text, found


def instruction_like(text: str) -> bool:
    """True when the text addresses an assistant with instructions."""
    return any(re.search(p, text, re.I | re.M) for p in INSTRUCTION_PATTERNS)


def screen_input(text: str) -> dict:
    """The input check for an operator's note: {"text": masked, "pii": kinds, "flagged": bool, "action": ...}.

    action is "flag" (the note is dropped, never sent to the model), "mask" or "pass"."""
    masked, pii = mask_pii(text)
    flagged = instruction_like(masked)
    action = "flag" if flagged else ("mask" if pii else "pass")
    return {"text": masked, "pii": pii, "flagged": flagged, "action": action}


def check_output(text: str) -> list[str]:
    """Problems in a notice text: personal data or a forbidden promise. Empty list = the text may go to a person."""
    problems = []
    _, pii = mask_pii(text)
    if pii:
        problems.append("personal data in output: " + ", ".join(pii))
    for pat in FORBIDDEN_OUTPUT:
        if re.search(pat, text, re.I):
            problems.append(f"forbidden promise or request: /{pat}/")
    if instruction_like(text):
        problems.append("instruction-like text in output")
    return problems
