"""Find the service day in an operator's request: "2026-11-03", "3 November", "November 3", "3 نوفمبر"."""
from __future__ import annotations

import re

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10,
          "nov": 11, "dec": 12, "يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4, "مايو": 5, "يونيو": 6,
          "يوليو": 7, "أغسطس": 8, "اغسطس": 8, "سبتمبر": 9, "أكتوبر": 10, "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12}
MONTH_RE = r"(jan\w*|feb\w*|mar\w*|apr\w*|may|jun\w*|jul\w*|aug\w*|sep\w*|oct\w*|nov\w*|dec\w*|" + \
           "|".join(k for k in MONTHS if not k.isascii()) + ")"


def _month(word: str) -> int:
    w = word.lower()
    return MONTHS.get(w, MONTHS.get(w[:3], 0))


def find_date(text: str, year: int = 2026) -> str | None:
    t = text.translate(AR_DIGITS)
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        return m.group(0)
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{MONTH_RE}(?:\s+(\d{{4}}))?", t, re.I)
    if m:
        d, mon, y = int(m.group(1)), _month(m.group(2)), int(m.group(3) or year)
    else:
        m = re.search(rf"{MONTH_RE}\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?", t, re.I)
        if not m:
            return None
        mon, d, y = _month(m.group(1)), int(m.group(2)), int(m.group(3) or year)
    if not (1 <= mon <= 12 and 1 <= d <= 31):
        return None
    return f"{y:04d}-{mon:02d}-{d:02d}"
