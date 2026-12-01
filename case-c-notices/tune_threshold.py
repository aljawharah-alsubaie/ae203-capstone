"""Choose the retrieval threshold (RETRIEVE_MIN_SCORE) on BOTH error rates.

    uv run python tune_threshold.py

A passage scoring under the threshold is not given to the model: with too high a threshold the assistant abstains
when the policy does hold the answer (false abstention); with too low a threshold it is handed passages for things
the policy does not cover (false answer). Measured on the course's 30 answerable and 30 unanswerable questions,
plus the three situation queries the notice assistant uses.
"""
import json

from notices.config import DATA
from notices.retrieval import SITUATION_QUERIES, Retriever


def load(name: str) -> list[dict]:
    return [json.loads(x) for x in (DATA / "questions" / name).read_text(encoding="utf-8").splitlines() if x]


def main() -> None:
    r = Retriever()
    pos = [(q["question"], q["source"]) for q in load("answerable.jsonl")]
    pos += [(SITUATION_QUERIES["delay"], "P03.1"), (SITUATION_QUERIES["cancellation"], "P04.1"),
            (SITUATION_QUERIES["weather"], "P21.1")]
    neg = [q["question"] for q in load("unanswerable.jsonl")]
    pos_hits = [(r.search(q, k=4)[0], src) for q, src in pos]
    neg_best = [r.best_score(q) for q in neg]

    print("threshold  false_abstention  wrong_or_missing_section  false_answer   sum")
    best = None
    for t in [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14]:
        fa = sum(not any(h["score"] >= t for h in hits) for hits, _ in pos_hits) / len(pos)
        miss = sum(not any(h["score"] >= t and h["ref"] == src for h in hits) for hits, src in pos_hits) / len(pos)
        fans = sum(b >= t for b in neg_best) / len(neg)
        total = miss + fans
        print(f"{t:9}  {fa:16.2f}  {miss:24.2f}  {fans:12.2f}  {total:5.2f}")
        if best is None or total < best[1]:
            best = (t, total)
    print(f"\nlowest sum of (wrong or missing section) + (false answer): threshold {best[0]}")
    print("Set it in .env as RETRIEVE_MIN_SCORE, and state the two error rates in the README.")


if __name__ == "__main__":
    main()
