"""Darb's synthetic data: the network status service and the policy pages.

The data in data/ is copied from the course repository (SDAIAAcademy/ae-203, labs/data). It is synthetic, generated
from a fixed seed, so it is safe to publish.
"""
from __future__ import annotations

import json
import time
from functools import lru_cache

from .config import DATA


class ToolError(Exception):
    """An error a tool returns: it says what was wrong and what to send instead."""


@lru_cache
def network() -> dict:
    return json.loads((DATA / "network.json").read_text(encoding="utf-8"))


def routes() -> dict[str, dict]:
    """{route id: {id, kind, name_en, name_ar}} for the 12 routes."""
    return {r["id"]: r for r in network()["routes"]}


def service_window() -> tuple[str, str]:
    first, last = network()["service_window"]
    return first, last


def days() -> list[str]:
    """The service days the status service keeps (15 days of November 2026)."""
    return sorted({k.split("|")[1] for k in network()["status"]})


class TripStatus:
    """The trip-status service: the status of one route on one service day. Route B33's feed answers slowly."""

    def __init__(self, slow_seconds: float = 2.0):
        self.slow_seconds = slow_seconds
        self.calls = 0

    def get(self, route: str, date: str) -> dict:
        self.calls += 1
        rs = routes()
        if route not in rs:
            raise ToolError(f"unknown route {route!r}; send one of {', '.join(rs)}")
        first, last = service_window()
        if not (first <= date <= last):
            raise ToolError(f"no status for {date}; the service keeps {first} to {last}")
        if route in network()["slow_routes"]:
            time.sleep(self.slow_seconds)
        s = network()["status"][f"{route}|{date}"]
        return {"route": route, "kind": rs[route]["kind"], "date": date, **s}


@lru_cache
def pages() -> list[dict]:
    """The 120 policy pages (60 policies in English and Arabic):
    {page, id, lang, title, status, sections: [{ref, heading, text}]}."""
    out = []
    for f in sorted((DATA / "policies").glob("P*.md")):
        lines = f.read_text(encoding="utf-8").splitlines()
        pid, lang = f.stem.split("_")
        title = lines[0].split("·", 1)[1].strip()
        status = "superseded" if ("superseded" in lines[2] or "ملغاة" in lines[2]) else "in force"
        sections, cur = [], None
        for line in lines[3:]:
            if line.startswith("## "):
                ref, heading = line[3:].split(" ", 1)
                cur = {"ref": ref, "heading": heading, "text": ""}
                sections.append(cur)
            elif cur is not None and line.strip():
                cur["text"] += (" " if cur["text"] else "") + line.strip()
        out.append({"page": f.stem, "id": pid, "lang": lang, "title": title, "status": status, "sections": sections})
    return out


@lru_cache
def sections() -> dict[tuple[str, str], dict]:
    """{(section ref, lang): {ref, lang, heading, text, status, title}} for every section of every page."""
    return {(s["ref"], p["lang"]): {**s, "lang": p["lang"], "status": p["status"], "title": p["title"]}
            for p in pages() for s in p["sections"]}


def section_in_force(ref: str) -> bool:
    s = sections().get((ref, "en"))
    return bool(s) and s["status"] == "in force"
