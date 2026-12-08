import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "use_case" / "evals")]
from harness import _jsonl  # noqa: E402
from helpers.adapter import AdapterCard  # noqa: E402

HERE = Path(__file__).parent / "adapters" / "fiberly-parse-r16"
EVALS = ROOT / "use_case" / "evals"
ATTACKS = {a["input"] for a in _jsonl("attacks.jsonl")}


# The headline run.py prints: outcome over the cases that are not attacks.
def outcome(run: Path) -> float:
    scores = [r["scores"]["outcome"] for r in json.loads(run.read_text())["results"] if r["input"] not in ATTACKS]
    return round(sum(scores) / len(scores), 4)


sweep = json.loads((HERE / "sweep.json").read_text())
lora = json.loads((HERE / "adapter" / "adapter_config.json").read_text())
card = AdapterCard(name="fiberly-parse-r16", base_model=lora["base_model_name_or_path"], base_licence="apache-2.0",
                   rank=lora["r"], alpha=lora["lora_alpha"], target_modules=sorted(lora["target_modules"]))
card.record_base(HERE / "base_config.json")
card.record_data(ROOT / "use_case" / "data" / "parse_train.jsonl", rows=sweep["final"]["rows"],
                 notes="Fiberly's parse step only; Haiku 5.5 labels through PARSE_PROMPT sha256 "
                       "3489004bdcd8ec5fa9fb49e84276f7558114ed668d6e253a8d26c5937b6d5486, checked against the Week 2 axes. "
                       "data_sha256 is the helper's first 32 hex characters; the full sha256 of the file is "
                       "60234d1e37bd2b5be0f0c962d441d500d974c4e295e0baceb7f4f3f9fa5a0688")
card.data_path = "use_case/data/parse_train.jsonl"
card.record_eval(baseline=outcome(EVALS / "week8_haiku_prompt.json"), candidate=outcome(EVALS / sys.argv[1]),
                 harness=f"use_case/evals/run.py, outcome, Haiku 5.5 against {sys.argv[1]}")
card.trained_at = f"2026-12-08 on Kaggle ({sweep['gpu']}), Unsloth LoRA in fp16, 1 epoch, lr 2e-4, loss on the answer only"
card.notes = (f"Rank sweep on 600 rows, held-out routing: " + ", ".join(f"r{s['rank']} {s['routing']}" for s in sweep["sweep"])
              + f". {sweep['chosen_because']}; final r{sweep['chosen_rank']} on all rows: routing {sweep['final']['routing']}.")
card.save(HERE / "card.json")
print(card)
print("gaps:", card.gaps())
