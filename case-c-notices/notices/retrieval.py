"""Search over the policy pages: BM25 (rank-bm25) on section chunks, English and Arabic.

Superseded pages (P31) are never indexed, and a passage that reads like an instruction to an assistant (P30.2) is
taken out before the model sees it. A passage scoring under the threshold is not given to the model at all.
"""
from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

from . import data as D
from .safety import instruction_like

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
STOP = {"the", "a", "an", "is", "are", "do", "does", "i", "my", "on", "of", "to", "in", "for", "can", "what", "how",
        "and", "or", "be", "it", "at", "with", "if", "will", "me", "هل", "في", "من", "على", "ما", "كم", "الى", "عن",
        "او", "و"}


def normalise(text: str) -> str:
    """Lower case; Arabic without diacritics or tatweel, one alef, taa marbuta as haa; Western digits."""
    text = re.sub(r"[ً-ْـ]", "", text.translate(AR_DIGITS))
    text = re.sub("[أإآ]", "ا", text).replace("ة", "ه").replace("ى", "ي")
    return text.lower()


def tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", normalise(text)) if w not in STOP]


class Retriever:
    def __init__(self):
        self.chunks = [{"ref": s["ref"], "lang": s["lang"], "text": f"{s['title']}. {s['heading']}. {s['text']}"}
                       for s in D.sections().values() if s["status"] == "in force"]
        self.index = BM25Okapi([tokens(c["text"]) or ["_"] for c in self.chunks])

    def search(self, query: str, k: int = 4, min_score: float = 0.0) -> tuple[list[dict], list[str]]:
        """Top passages for the query: ([{ref, lang, text, score}], [refs taken out as instruction-like])."""
        scores = self.index.get_scores(tokens(query))
        order = sorted(range(len(scores)), key=lambda i: -scores[i])
        hits, flagged = [], []
        for i in order:
            if len(hits) >= k or scores[i] < min_score:
                break
            c = self.chunks[i]
            if instruction_like(c["text"]):
                flagged.append(c["ref"])
                continue
            hits.append({**c, "score": round(float(scores[i]), 2)})
        return hits, flagged

    def best_score(self, query: str) -> float:
        return float(max(self.index.get_scores(tokens(query)), default=0.0))


# What riders may claim in each situation, and the search query that finds it.
SITUATION_QUERIES = {
    "delay": "refund for delays metro or bus journey delayed minutes",
    "cancellation": "refund for cancelled trips next trip same route",
    "weather": "weather disruption sandstorm heavy rain buses",
}


def situations(disruptions: list[dict]) -> list[str]:
    """Which kinds of rider rights a day's disruptions call for."""
    out = []
    if any(d["delay_minutes"] > 0 for d in disruptions):
        out.append("delay")
    if any(d["cancelled_trips"] > 0 for d in disruptions):
        out.append("cancellation")
    if any((d.get("reason_en") or "") == "weather" for d in disruptions):
        out.append("weather")
    return out
