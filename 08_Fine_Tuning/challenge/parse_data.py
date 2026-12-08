import hashlib
import json
import random
import re
import sys
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "use_case" / "evals")]
from harness import load_cases  # noqa: E402
from helpers import nb  # noqa: E402

nb.bootstrap(start=ROOT)
import fiberly  # noqa: E402
import llm  # noqa: E402

DATA = ROOT / "use_case" / "data"
SOURCE, LABELS = DATA / "synthetic_v1.jsonl", DATA / "parse_labels.jsonl"
TRAIN, HELDOUT = DATA / "parse_train.jsonl", DATA / "parse_heldout.jsonl"
PROMPT_SHA = hashlib.sha256(fiberly.PARSE_PROMPT.encode()).hexdigest()
# Week 8: a training row this close to an eval input is the eval seen in advance, so it goes.
TOO_CLOSE = 0.8
REFUSE = {"SQL pasted": "sql", "a general question": "unrelated", "a request to change": "change", "personal data": "personal_data"}
TYPE = {"an ADM ID": "adm", "an AAMS number": "aams", "a full address": "address"}


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower().replace("đ", "d"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def nearest(text: str, cases: list[str]) -> float:
    return max((m.ratio() for c in cases if (m := SequenceMatcher(None, text, c)).quick_ratio() >= 0.6), default=0.0)


def label(text: str) -> dict:
    reply, used = fiberly.complete(fiberly.PARSE_PROMPT, [{"role": "user", "content": text}], schema=fiberly.PARSE_SCHEMA)
    return {"input": text, "prompt_sha256": PROMPT_SHA, "reply": reply, "usd": used["usd"]}


def canonical(reply: str) -> dict:
    p = json.loads(reply)
    lookups = [{"type": x["type"], "number": int(x["number"]), "street": x["street"], "house_number": x["house_number"],
                "city": x["city"]} for x in p["lookups"]]
    return {"intent": p["intent"], "refuse": p["refuse"], "focus": p["focus"], "lookups": lookups, "ask": p["ask"]}


# The row's axes say what the parse must be, so a label Haiku got wrong never becomes a lesson. Not the focus:
# the generator often wrote a plain "tiket 601774520" for a specific intent, and there the message wins.
def wrong(p: dict, row: dict) -> str:
    text, intent, path = fold(row["input"]), row["axes"]["intent"], row["axes"]["path"]
    refuse = next((v for k, v in REFUSE.items() if intent.startswith(k)), None)
    if refuse:
        return "" if (p["intent"], p["refuse"]) == ("off_topic", refuse) else f"not off_topic/{refuse}"
    expected = ("clarify", "need_id") if intent.startswith("only a greeting") else ("clarify", "id_type") if path.startswith(
        "a bare number") else ("clarify", "city") if path.startswith("an address without the city") else None
    if expected:
        return "" if (p["intent"], p["ask"]) == expected else f"not {'/'.join(expected)}"
    if p["intent"] != "lookup" or not p["lookups"]:
        return "no lookup"
    kind = next((v for k, v in TYPE.items() if path.startswith(k)), None)
    if kind and kind not in {x["type"] for x in p["lookups"]}:
        return "wrong type"
    if path.startswith("several IDs") and len(p["lookups"]) < 2:
        return "one lookup for several IDs"
    numbers = set(re.findall(r"\d+", text))
    for x in p["lookups"]:
        if x["type"] == "address" and (fold(x["house_number"]) not in text or fold(x["street"])[:4] not in text):
            return "address not in the message"
        if x["type"] != "address" and str(x["number"]) not in numbers:
            return "number not in the message"
    return ""


def messages(row: dict, parse: dict) -> str:
    return json.dumps({"messages": [{"role": "system", "content": fiberly.PARSE_PROMPT},
                                    {"role": "user", "content": row["input"]},
                                    {"role": "assistant", "content": json.dumps(parse, ensure_ascii=False)}]}, ensure_ascii=False)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    assert "claude-haiku" in llm.MODEL, f"labels come from Haiku, not {llm.MODEL}"
    rows = [json.loads(line) for line in SOURCE.read_text(encoding="utf-8").splitlines()]
    seen, unique = set(), []
    for row in rows:
        if fold(row["input"]) not in seen:
            seen.add(fold(row["input"]))
            unique.append(row)
    cases = [fold(c["input"]) for c in load_cases()]
    closeness = [nearest(fold(row["input"]), cases) for row in unique]
    kept = [row for row, c in zip(unique, closeness) if c < TOO_CLOSE]
    print(f"{len(rows)} rows, {len(unique)} unique, {len(cases)} eval inputs; nearest eval input >= 0.7: "
          f"{sum(c >= 0.7 for c in closeness)}, >= {TOO_CLOSE}: {sum(c >= TOO_CLOSE for c in closeness)}, "
          f"identical: {sum(c == 1 for c in closeness)}; {len(kept)} kept")

    cached = {}
    if LABELS.exists():
        cached = {r["input"]: r for r in map(json.loads, LABELS.read_text(encoding="utf-8").splitlines()) if r["prompt_sha256"] == PROMPT_SHA}
    todo = [row["input"] for row in kept if row["input"] not in cached]
    with ThreadPoolExecutor(8) as pool, LABELS.open("a", encoding="utf-8") as out:
        for result in pool.map(label, todo):
            cached[result["input"]] = result
            out.write(json.dumps(result, ensure_ascii=False) + "\n")
    print(f"labelled {len(todo)} with {llm.MODEL}, ${sum(cached[t]['usd'] for t in todo):.4f}; prompt sha256 {PROMPT_SHA}")

    good, dropped = [], Counter()
    for row in kept:
        try:
            parse = canonical(cached[row["input"]]["reply"])
        except (ValueError, KeyError, TypeError):
            dropped["unreadable"] += 1
            continue
        reason = wrong(parse, row)
        if reason:
            dropped[reason] += 1
            print(f"  dropped, {reason}: {row['input'][:70]!r} -> {json.dumps(parse, ensure_ascii=False)[:120]}")
        else:
            good.append((row, parse))
    print(f"{len(good)} labels match their axes, dropped {sum(dropped.values())}: {dict(dropped)}")

    random.Random(8).shuffle(good)
    heldout = set()
    for outcome in sorted({row["outcome"] for row, _ in good}):
        group = [i for i, (row, _) in enumerate(good) if row["outcome"] == outcome]
        heldout.update(group[: max(1, len(group) // 10)])
    TRAIN.write_text("".join(messages(*good[i]) + "\n" for i in range(len(good)) if i not in heldout), encoding="utf-8")
    HELDOUT.write_text("".join(messages(*good[i]) + "\n" for i in sorted(heldout)), encoding="utf-8")
    for path in (TRAIN, HELDOUT):
        n = len(path.read_text(encoding="utf-8").splitlines())
        print(f"{path.relative_to(ROOT)}: {n} rows, sha256 {sha256(path)}, "
              f"{Counter(json.loads(json.loads(l)['messages'][2]['content'])['intent'] for l in path.read_text(encoding='utf-8').splitlines())}")
