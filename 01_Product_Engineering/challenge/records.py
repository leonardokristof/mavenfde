import json
import os
import re
import unicodedata
from functools import cache
from pathlib import Path

from rank_bm25 import BM25Okapi

CORPUS = Path(os.getenv("CORPUS_PATH") or Path(__file__).resolve().parents[2] / "use_case" / "data" / "synthetic_sonnet.jsonl")


def load_records() -> list[dict]:
    rows = CORPUS.read_text(encoding="utf-8").splitlines()
    return [{"id": f"r{n:04d}", **json.loads(row)} for n, row in enumerate(rows, 1)]


def tokenize(text: str, fold: bool = True) -> list[str]:
    if not fold:
        return re.findall(r"[a-z0-9£$%]+", text.lower())
    text = unicodedata.normalize("NFKD", text.lower().replace("đ", "d"))
    return re.findall(r"\d+/\d+|[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c)))


# Week 9: an operator reads only the areas their login allows, the city in the record's project name.
# The index is built from those records alone, so a record they may not read never even ranks.
def area(record: dict) -> str | None:
    found = re.search(r"Naziv projekta: (?:FTTH|EUBB_\d+)_([A-Z]+)", record.get("context") or record["output"])
    return found and found[1]


def allowed(record: dict, areas: frozenset | None) -> bool:
    return areas is None or area(record) in areas


@cache
def _store(areas: frozenset | None = None):
    records = [r for r in load_records() if r["outcome"] == "answered" and allowed(r, areas)]
    numbers = {n: r for r in records for n in re.findall(r"\b\d{5,10}\b", r["output"])}
    return records, BM25Okapi([tokenize(r["output"]) for r in records]), numbers


def by_number(number: str, areas: frozenset | None = None) -> list[dict]:
    record = _store(areas)[2].get(number)
    return [record] if record else []


def search(query: str, k: int, areas: frozenset | None = None) -> list[dict]:
    records, bm25, _ = _store(areas)
    scores = bm25.get_scores(tokenize(query))
    return [records[i] for i in sorted(range(len(records)), key=scores.__getitem__, reverse=True)[:k]]
