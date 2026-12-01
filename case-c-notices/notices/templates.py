"""A notice written by code from the status data: used as the fallback when the model fails its checks, when the
cost limit is reached, and by the offline stand-in. Every number comes straight from the data, so it always passes."""
from __future__ import annotations

from . import data as D

MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]
MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر",
             "ديسمبر"]


def date_en(date: str) -> str:
    y, m, d = (int(x) for x in date.split("-"))
    return f"{d} {MONTHS_EN[m - 1]} {y}"


def date_ar(date: str) -> str:
    y, m, d = (int(x) for x in date.split("-"))
    return f"{d} {MONTHS_AR[m - 1]} {y}"


def line_en(s: dict) -> str:
    r = D.routes()[s["route"]]
    parts = []
    if s["delay_minutes"]:
        parts.append(f"delayed by {s['delay_minutes']} minutes")
    if s["cancelled_trips"]:
        parts.append(f"{s['cancelled_trips']} cancelled trip{'s' if s['cancelled_trips'] != 1 else ''}")
    why = f" due to {s['reason_en']}" if s.get("reason_en") else ""
    return f"{s['route']} ({r['name_en']}): {' and '.join(parts)}{why}."


def line_ar(s: dict) -> str:
    r = D.routes()[s["route"]]
    parts = []
    if s["delay_minutes"]:
        parts.append(f"تأخير {s['delay_minutes']} دقيقة")
    if s["cancelled_trips"]:
        parts.append(f"إلغاء {s['cancelled_trips']} رحلة")
    why = f" بسبب {s['reason_ar']}" if s.get("reason_ar") else ""
    return f"{s['route']} ({r['name_ar']}): {' و'.join(parts)}{why}."


def write_texts(date: str, disrupted: list[dict], unavailable: list[str], refs: list[str]) -> tuple[str, str]:
    en = [f"Service notice for {date_en(date)}."] + [line_en(s) for s in disrupted]
    ar = [f"إشعار الخدمة ليوم {date_ar(date)}."] + [line_ar(s) for s in disrupted]
    if unavailable:
        en.append(f"The status of {', '.join(unavailable)} could not be read; please check the Darb app before "
                  f"you travel.")
        ar.append(f"تعذّرت قراءة حالة {'، '.join(unavailable)}؛ يرجى مراجعة تطبيق درب قبل السفر.")
    if refs:
        en.append(f"What you may claim is set out in Darb's policy ({', '.join(refs)}), quoted below. "
                  f"A staff member decides every refund.")
        ar.append(f"ما يحق لك المطالبة به موضّح في سياسة درب ({'، '.join(refs)})، كما هو مقتبس أدناه. "
                  f"يقرّر موظف من درب كل طلب استرداد.")
    return " ".join(en), " ".join(ar)
