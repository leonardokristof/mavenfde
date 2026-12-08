import glob
import json
import os
import random
import subprocess
import sys
import time
import unicodedata

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "unsloth"], check=True)

from unsloth import FastLanguageModel  # noqa: E402
from unsloth.chat_templates import train_on_responses_only  # noqa: E402
import torch  # noqa: E402
from datasets import Dataset  # noqa: E402
from trl import SFTConfig, SFTTrainer  # noqa: E402

BASE = os.getenv("BASE", "Qwen/Qwen3-1.7B")
RANKS = [2, 4, 8, 16]
SWEEP_ROWS = 600
PASS = 0.95
OUT = "/kaggle/working"
train_rows = [json.loads(line) for line in open(glob.glob("/kaggle/input/**/parse_train.jsonl", recursive=True)[0])]
heldout = [json.loads(line) for line in open(glob.glob("/kaggle/input/**/parse_heldout.jsonl", recursive=True)[0])]
results = {"base": BASE, "gpu": torch.cuda.get_device_name(0), "train_rows": len(train_rows), "heldout_rows": len(heldout), "sweep": []}


def save():
    json.dump(results, open(f"{OUT}/sweep.json", "w"), indent=2)


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text).lower().replace("đ", "d"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


# What decides where Fiberly goes next: everything but focus, with street and city folded.
def routing(p: dict) -> tuple:
    return (p["intent"], p["refuse"], p["ask"],
            tuple((x["type"], int(x["number"]), fold(x["street"]), fold(x["house_number"]), fold(x["city"])) for x in p["lookups"]))


def load():
    model, tokenizer = FastLanguageModel.from_pretrained(BASE, max_seq_length=2048, load_in_4bit=False, dtype=torch.float16)
    return model, tokenizer


def text(tokenizer, messages: list, prompt_only: bool = False) -> str:
    return tokenizer.apply_chat_template(messages[:2] if prompt_only else messages, tokenize=False,
                                         add_generation_prompt=prompt_only, enable_thinking=False)


def train(rank: int, rows: list):
    model, tokenizer = load()
    model = FastLanguageModel.get_peft_model(model, r=rank, lora_alpha=2 * rank, lora_dropout=0, bias="none",
                                             target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
                                             use_gradient_checkpointing="unsloth", random_state=8)
    data = Dataset.from_list([{"text": text(tokenizer, r["messages"])} for r in rows])
    trainer = SFTTrainer(model=model, tokenizer=tokenizer, train_dataset=data, args=SFTConfig(
        dataset_text_field="text", per_device_train_batch_size=4, gradient_accumulation_steps=2,
        num_train_epochs=1, learning_rate=2e-4, warmup_steps=5, lr_scheduler_type="linear", fp16=True, bf16=False,
        logging_steps=10, optim="adamw_8bit", seed=8, output_dir=f"{OUT}/tmp", report_to="none", save_strategy="no"))
    trainer = train_on_responses_only(trainer, instruction_part="<|im_start|>user\n", response_part="<|im_start|>assistant\n")
    started = time.time()
    stats = trainer.train()
    return model, tokenizer, {"rank": rank, "rows": len(rows), "train_loss": round(stats.training_loss, 4),
                              "train_seconds": round(time.time() - started)}


def score(model, tokenizer) -> dict:
    FastLanguageModel.for_inference(model)
    tokenizer.padding_side = "left"
    exact = routed = unreadable = 0
    started = time.time()
    for i in range(0, len(heldout), 16):
        batch = heldout[i:i + 16]
        inputs = tokenizer([text(tokenizer, r["messages"], prompt_only=True) for r in batch], return_tensors="pt", padding=True).to("cuda")
        out = model.generate(**inputs, max_new_tokens=200, do_sample=False)
        for r, ids in zip(batch, out):
            reply = tokenizer.decode(ids[inputs["input_ids"].shape[1]:], skip_special_tokens=True).replace("<think>", "").replace("</think>", "").strip()
            want = json.loads(r["messages"][2]["content"])
            try:
                got = json.loads(reply)
                exact += got == want
                routed += routing(got) == routing(want)
            except (ValueError, KeyError, TypeError):
                unreadable += 1
    n = len(heldout)
    return {"exact": round(exact / n, 4), "routing": round(routed / n, 4), "unreadable": unreadable,
            "eval_seconds": round(time.time() - started)}


sample = random.Random(8).sample(train_rows, min(SWEEP_ROWS, len(train_rows)))
for rank in RANKS:
    model, tokenizer, row = train(rank, sample)
    row.update(score(model, tokenizer))
    results["sweep"].append(row)
    print(row, flush=True)
    save()
    del model
    torch.cuda.empty_cache()

passing = [row for row in results["sweep"] if row["routing"] >= PASS]
chosen = (passing or sorted(results["sweep"], key=lambda row: -row["routing"]))[0]["rank"]
results["chosen_rank"], results["chosen_because"] = chosen, (f"smallest rank with routing >= {PASS}" if passing else "none passed, the best one")
save()

model, tokenizer, row = train(chosen, train_rows)
row.update(score(model, tokenizer))
results["final"] = row
print("final", row, flush=True)
save()
model.save_pretrained(f"{OUT}/adapter")
tokenizer.save_pretrained(f"{OUT}/adapter")
json.dump(model.config.to_dict(), open(f"{OUT}/base_config.json", "w"), indent=2, default=str)
model.save_pretrained_gguf(f"{OUT}/gguf", tokenizer, quantization_method="q8_0")
results["gguf"] = sorted(os.listdir(f"{OUT}/gguf"))
save()
