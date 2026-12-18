"""Week 10 load test: how many questions at once Fiberly holds before it slows down (S19 Task 4, against Fiberly itself).

Sends the Week 3 labelled questions to `answer_from_records` at rising concurrency and times each request end to end.
Point it at a container you are allowed to load, never at a shared environment:

    cd 01_Product_Engineering/challenge
    uv run python ../../use_case/evals/load.py http://localhost:7861/
"""
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from gradio_client import Client

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:7861/"
LEVELS = (1, 2, 4, 8, 16)
QUESTIONS = [json.loads(line)["question"] for line in (Path(__file__).parent / "retrieval.jsonl").open(encoding="utf-8")]


def one(question: str) -> tuple[float, bool]:
    """One request, its own client, timed from send to the full answer."""
    started = time.time()
    try:
        outcome = json.loads(Client(URL, verbose=False).predict(question, None, api_name="/answer_from_records"))["outcome"]
        return time.time() - started, outcome != "error"
    except Exception:
        return time.time() - started, False


def p95(values: list[float]) -> float:
    return sorted(values)[max(0, round(0.95 * len(values)) - 1)]


rows, asked = [], 0
for level in LEVELS:
    batch = [QUESTIONS[(asked + i) % len(QUESTIONS)] for i in range(level * 3)]
    asked += len(batch)
    started = time.time()
    with ThreadPoolExecutor(level) as pool:
        results = list(pool.map(one, batch))
    wall = time.time() - started
    seconds = [s for s, _ in results]
    rows.append({"concurrency": level, "requests": len(batch), "errors": sum(not ok for _, ok in results),
                 "per_minute": round(60 * len(batch) / wall, 1), "p50_s": round(statistics.median(seconds), 2),
                 "p95_s": round(p95(seconds), 2)})
    print(rows[-1], flush=True)

print(json.dumps(rows))
