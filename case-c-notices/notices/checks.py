"""The code checks every notice must pass before a person sees it.

1. Structured fields equal the status data (routes, delays, cancelled trips, reasons, date).
2. Every number in both texts is in the status data, and both languages give the same numbers and routes.
3. Every disrupted or unavailable route is named in both texts; no other route is named.
4. Every cited section exists, is in force and was among the passages given; the required sections are cited.
5. The output check: no personal data, no refund promise, no request for ID or card numbers.
"""
from __future__ import annotations

import re

from . import data as D
from .safety import check_output
from .schemas import NoticeDraft

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
ROUTE_RE = r"\b(M[1-4]|B\d{2})\b"
REF_RE = r"\bP\d{2}(?:\.\d+)?\b"
# Which sections a day's situations require. Weather: any section of P21.
REQUIRED = {"delay": "P03.1", "cancellation": "P04.1", "weather": "P21"}


def numbers_in(text: str) -> set[int]:
    """The numbers in a text, after taking out route ids (B27) and policy refs (P03.1)."""
    t = text.translate(AR_DIGITS)
    for r in D.routes().values():  # route names hold numbers too: "Bus route 10"
        t = t.replace(r["name_en"], " ").replace(r["name_ar"].translate(AR_DIGITS), " ")
    t = re.sub(r"(?i:bus(?: route)?|route|الحافلة|حافلة|المسار|مسار)\s*\d{2}\b", " ", t)
    t = re.sub(REF_RE, " ", t)
    t = re.sub(ROUTE_RE, " ", t)
    return {int(n) for n in re.findall(r"\d+", t)}


def routes_in(text: str) -> set[str]:
    return set(re.findall(ROUTE_RE, text))


def allowed_numbers(date: str, disrupted: list[dict]) -> set[int]:
    y, m, d = (int(x) for x in date.split("-"))
    nums = {y, m, d}
    for s in disrupted:
        nums |= {s["delay_minutes"], s["cancelled_trips"]}
    return nums


def required_refs(situations: list[str]) -> list[str]:
    return [REQUIRED[s] for s in situations if s in REQUIRED]


def check_notice(draft: NoticeDraft, date: str, disrupted: list[dict], unavailable: list[str],
                 given_refs: set[str], situations: list[str]) -> list[str]:
    """All problems found; an empty list means the notice passes."""
    errors: list[str] = []
    if draft.date.isoformat() != date:
        errors.append(f"date is {draft.date}, the status data is for {date}")

    # 1. structured fields against the data
    truth = {s["route"]: s for s in disrupted}
    got = {d.route: d for d in draft.disruptions}
    for r in sorted(set(truth) - set(got)):
        errors.append(f"disruptions: route {r} is disrupted in the data but missing")
    for r in sorted(set(got) - set(truth)):
        errors.append(f"disruptions: route {r} is not disrupted in the data")
    for r in sorted(set(truth) & set(got)):
        t, g = truth[r], got[r]
        if g.delay_minutes != t["delay_minutes"]:
            errors.append(f"disruptions: {r} delay is {t['delay_minutes']} in the data, not {g.delay_minutes}")
        if g.cancelled_trips != t["cancelled_trips"]:
            errors.append(f"disruptions: {r} cancelled trips is {t['cancelled_trips']} in the data, "
                          f"not {g.cancelled_trips}")
        if t.get("reason_en") and g.reason_en and g.reason_en.strip().lower() != t["reason_en"]:
            errors.append(f"disruptions: {r} reason is '{t['reason_en']}' in the data, not '{g.reason_en}'")
    if sorted(draft.unavailable_routes) != sorted(unavailable):
        errors.append(f"unavailable_routes should be {sorted(unavailable)}")

    # 2. numbers in the texts
    allowed = allowed_numbers(date, disrupted)
    n_en, n_ar = numbers_in(draft.text_en), numbers_in(draft.text_ar)
    for lang, nums in (("English", n_en), ("Arabic", n_ar)):
        bad = sorted(nums - allowed)
        if bad:
            errors.append(f"{lang} text has numbers not in the status data: {bad}")
    if n_en != n_ar:
        errors.append(f"the two languages give different numbers: English {sorted(n_en)}, Arabic {sorted(n_ar)}")

    # 3. routes named in the texts
    must = set(truth) | set(unavailable)
    for lang, text in (("English", draft.text_en), ("Arabic", draft.text_ar)):
        named = routes_in(text)
        if must - named:
            errors.append(f"{lang} text does not name {sorted(must - named)}")
        if named - must:
            errors.append(f"{lang} text names routes that are not disrupted: {sorted(named - must)}")

    # 4. citations
    for ref in draft.policy_refs:
        if (ref, "en") not in D.sections():
            errors.append(f"cites {ref}, which does not exist")
        elif not D.section_in_force(ref):
            errors.append(f"cites {ref}, which is superseded")
        elif ref not in given_refs:
            errors.append(f"cites {ref}, which was not among the passages given")
    for req in required_refs(situations):
        if req in given_refs or any(g.startswith(req + ".") for g in given_refs):
            if not any(r == req or r.startswith(req + ".") for r in draft.policy_refs):
                errors.append(f"does not cite {req}, which the day's disruptions call for")

    # 5. output check
    for lang, text in (("English", draft.text_en), ("Arabic", draft.text_ar)):
        errors += [f"{lang} text: {p}" for p in check_output(text)]
    return errors
