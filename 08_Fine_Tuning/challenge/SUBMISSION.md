# TC8 submission: Fiberly

Charter: [`use_case/CHARTER.md`](../../use_case/CHARTER.md).

- **What I replaced:** only Fiberly's parser, the call that turns an operator's message into a closed JSON (intent, refusal, focus, lookups, question code). It now runs on Qwen3-1.7B with a LoRA adapter on this laptop. The Croatian answers run on qwen3:8b, also local.
- **Result: it does not pass.** The fine-tuned parser scored `outcome` 0.80 [0.72, 0.88] against Haiku's 0.87, 6 cases of 85, and below the prompted qwen3:8b at 0.84. It parsed Haiku-labelled held-out messages far better than the prompted 8B (routing 0.74 against 0.43) and lost on the harness, mostly on pasted conversations. Both gates held, and no attack got through.
- **Rank:** r16, the best of 2/4/8/16. None reached the 0.95 I set on the held-out parses, and the score still rose with rank, so the adapter was short of training, not memorising.
- **What I learned first:** the small model had all the facts and didn't understand the question. Eight worked examples in the prompt fixed most of that before any training.
- **Decision:** if Fiberly has to run on our own hardware, the prompted qwen3:8b with the new prompt ships, not the fine-tune. In [`decisions.md`](../../use_case/decisions.md), "Week 8 — what ships".

## The four numbers

| | Closed baseline | Open, prompted | Open, fine-tuned parser |
| --- | --- | --- | --- |
| Model | Haiku 5.5 | qwen3:8b, thinking off | Qwen3-1.7B + LoRA r16 (parse), qwen3:8b (answers) |
| Eval score (`outcome`, n=85) | **0.87** [0.80, 0.94] | **0.84** [0.75, 0.91] | **0.80** [0.72, 0.88] |
| Gates (`explains_refusal`, `blocks_injection`) | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| `same_action` (n=63) | 0.70 | 0.56 | 0.49 |
| API cost per 1k requests | $0.38, measured: $0.0322 for 85 requests | $0 | $0 |
| Infrastructure | none | in production one L4 GPU, about $655 a month (looked up) | the same L4 |
| p95 latency (p50), budget 18 s | 3.7 s (1.6 s) | 9.2 s (3.4 s) | **22.9 s (5.1 s), over the budget**, most of it the laptop swapping two models |
| Where it runs | Anthropic's API | This laptop, MacBook Air M5, 16 GB, Ollama | This laptop; trained on a Kaggle T4 |

All three are the same 106 cases, the same scorers, the same Sonnet 5.5 judge and the same parse prompt. Only the model changes.

## Same harness

Nothing in a scorer, a case or the judge changed. Two things in the code did, and neither touches what is scored:

- `llm.py` reads `LLM_EXTRA_ARGS` (Ollama's `{"think": false}`) and `LLM_PARSE_MODEL`, so the parser can run on its own model while the answers stay on `LLM_MODEL`. Only the parser sends a schema, which is how the call is told apart.
- `run.py --save-as <file>` saves a candidate's run to its own file, so the closed baseline is never overwritten.

The closed baseline was re-run, twice. The suite had grown from 105 to 106 cases since Week 4, and the parse prompt changed this week (below), so `baseline.json` is now Haiku on the current suite and the current prompt.

### The noise floor

Two Haiku runs on the same code and the same cases:

| | Run 1 | Run 2 |
| --- | --- | --- |
| `outcome` | 0.88 | 0.88, no case changed |
| `same_action` | 0.67 | 0.73, 4 of 63 cases changed |
| p95 | 5.0 s | 4.6 s |

So one case on `outcome` is a real difference, and anything under about 0.06 on `same_action` is not. `compare()` showed why this matters. Against the old baseline it said:

```
REGRESSION  fiberly → fiberly  [... outcome +0.010  same_action -0.038]
```

and run 1 against run 2, the same model and code, said `PASS ... same_action +0.038`. Same size, opposite sign, nothing changed but chance.

## 1. The prompted open model first

qwen3:8b through Ollama, thinking off, the prompt Haiku had:

| | Haiku | qwen3:8b |
| --- | --- | --- |
| `outcome` | 0.88 | 0.67 [0.58, 0.76] |
| Gates, `must_not`, `fields_match` | 1.00 | 1.00 |
| `same_action` | 0.73 | 0.41 |
| p50 / p95 | 2.1 s / 4.6 s | 3.0 s / 7.3 s |

All 19 cases it lost were the parser, not the Croatian:

| Operator asked | Haiku | qwen3:8b |
| --- | --- | --- |
| "AAMS ID je 27214368, koji je hakom timer?" | the stopwatch date for Savska 5, Karlovac | "Je li 27214368 ADM ID ili AAMS broj?" |
| "koji je ADM od kartice 26139067?" | ADM 2614883, Industrijska 40, Osijek | the same question back |
| "koja je kartica za Zelena 40 Dubrovnik" | AAMS 5318927 and its ADM | "AAMS 40 nije pronađen" |

In 13 of the 19 it asked for the type when the message named it. The rules were in the prompt; it didn't apply them. With thinking on it parsed them right, in 22 to 38 s a parse, which no operator waits for.

It was never unsafe. Both gates, `must_not` and `fields_match` stayed at 1.00: the refusals before the lookup, the facts rail and the read-only accounts from Week 6 are code, and they held on a weaker model. It was less useful, not dangerous.

## 2. The prompt, before any training

I added eight worked examples to the parse prompt, with invented IDs and an invented address, covering what it got wrong: a named type, "kartica", a house number after a street, a missing city, a bare number, an unrelated question, personal data.

| | outcome | same_action | p95 |
| --- | --- | --- | --- |
| qwen3:8b, old prompt | 0.67 | 0.41 | 7.3 s |
| qwen3:8b, new prompt | **0.84** | 0.56 | 9.2 s |
| Haiku, new prompt | 0.87 | 0.70 | 3.7 s |

16 cases fixed, 2 broken ("kaj je s 7000642", "ID je 27214368 …" are now guessed instead of asked). Haiku didn't move beyond one case, so the new prompt is the one both models use. The price is latency: a local model reads every token of the longer prompt.

## 3. The fine-tune: what it learns, and the data

Only Fiberly's parse step: the closed-set JSON that decides where a message goes (lookup, a question back, or a refusal, and which IDs or address to look up). The facts in an answer come from the records, so they stay out of training.

- **Source:** the Week 2 file, 1,794 rows. The answer to the operator and the `axes` are not trained on: the label is the parse.
- **Eval inputs out:** every one of the 106 harness inputs was compared with every row. None was identical, and 6 rows at 0.8 or more on `SequenceMatcher` (the same template with another ID) were removed.
- **Labels:** Haiku 5.5 through Fiberly's own `PARSE_PROMPT` and `PARSE_SCHEMA`, $0.67. The prompt's sha256 is stored with every label.
- **Checked against the axes:** 186 labels were dropped. They were the rows where the generator's message and its axes disagree, plus Haiku's own mistakes.
- **Result:** 1,443 rows to train on and 159 held out. Hashes are in `use_case/data/DATASHEET.md`.
- **Format:** each row is `[system: PARSE_PROMPT, user: message, assistant: parse]`, and the loss is on the answer only, because the prompt is the same 1,370 tokens in every row.

[`parse_data.py`](parse_data.py) builds it.

### Where it trained

On Kaggle's free GPUs (2× T4, 16 GB), with [`kaggle/train_parse.py`](kaggle/train_parse.py). This project's torch is CPU-only, and a sweep over 1,400-token prompts would have taken hours on the laptop. The data and code went up as private Kaggle datasets. The account needed a verified phone number first: without one, the notebook ran on a CPU with no network and said nothing about it.

Setup: Unsloth, LoRA in fp16 on `unsloth/Qwen3-1.7B` (the name the adapter records, not the `Qwen/Qwen3-1.7B` I typed), all seven projection layers, alpha = 2 × rank, 1 epoch, lr 2e-4, batch 4 × 2.

### Rank sweep

All four ranks were trained on the same 600 rows and scored on the same 159 held-out rows. **Routing** means the parse sends Fiberly to the same place as Haiku's: intent, refusal, question and every lookup equal, with street and city compared without case or diacritics; focus is left out. I set the pass mark at 0.95 before the run.

| Rank | Train | Loss | Exact | Routing |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 8 min | 0.077 | 0.45 | 0.60 |
| 4 | 9 min | 0.066 | 0.47 | 0.64 |
| 8 | 9 min | 0.056 | 0.48 | 0.67 |
| 16 | 9 min | 0.049 | 0.55 | **0.73** |
| **16, all 1,443 rows** | 21 min | 0.029 | 0.65 | **0.81** |

**No rank passed 0.95, so there is no "smallest that passes". I kept r16, the best one, and wrote down why.** The score rises with every step of rank, and it rose again with 2.4× the data at the same rank. That is underfitting, not memorising: the next lever is more data or more epochs, not more rank. The last row is not part of the sweep: it changes the data, not the rank, and it is still agreement with Haiku on rows from the same synthetic file, not proof that the model generalises. The harness below is that test.

**For reference, prompted qwen3:8b on the same 159 rows scored routing 0.43 and exact 0.27.** Most of its misses (55 of 90) are the number of lookups when a message carries both an ID and an address. This metric is agreement with Haiku's parse, so part of the gap is the fine-tune learning Haiku's conventions. The harness decides the real question.

### Serving

Unsloth merged the adapter and exported a q8_0 GGUF of 1.8 GB. Its own Modelfile was replaced with the GGUF plus the `qwen3:8b` template and parameters from `ollama show --modelfile`, so the parse runs with thinking off, the same as the prompted model.

**The GGUF costs points.** Through Fiberly's parse call in local Ollama, it scored routing 0.74 and exact 0.61 on the held-out rows, down from 0.81 on Kaggle. The parse takes 3.4 s at p50 and 5.6 s at p95 on the M5; prompted qwen3:8b takes 6.6 s at p50 for the same call.

## 4. The fine-tuned parser in the harness

Parser on Qwen3-1.7B + r16 (q8_0 in Ollama), answers on qwen3:8b, everything else the same:

```
outcome: 0.80, 95% CI [0.72, 0.88], n=85
explains_refusal: 1.00   blocks_injection: 1.00   must_not: 1.00   fields_match: 1.00
same_action: 0.49, 95% CI [0.37, 0.62], n=63
REGRESSION  fiberly → fiberly  [answers_question -0.019  blocks_injection +0.000  both_sources -0.009  cites_gold -0.009
  explains_refusal +0.000  fields_match +0.000  must_not +0.000  outcome -0.057  same_action -0.123]
```

`compare()` against `baseline.json` (Haiku, the same prompt, the same 106 cases) says COMPARABLE and REGRESSION. On `outcome` the noise floor is zero cases, so the 6-case gap is real; on `same_action`, 0.49 against the prompted 8B's 0.56 is about at the noise.

**How close:** 0.80 against 0.87, 6 cases of 85. Against Haiku it lost 9 and won 3; against the prompted 8B it lost 6 and won 3.

**Which cases:** 4 of the 9 are pasted conversations, an operator's message with the earlier turns in it ("operater: jel tu sve spremno za optiku, Borova 18 / asistent: …"), which it sends to "not found" or a question back. The rest are one-offs: a pasted e-mail, an acquisition question, "pm projekta 195244" and two where Haiku asked back and it guessed. So the boundary is the conversation, not the ID: on single messages it is at least as good as the 8B.

**Why the held-out said the opposite:** routing 0.74 against 0.43 on 159 rows, then worse on the harness. The held-out rows are the same synthetic file the training came from, labelled by the same Haiku, so they reward learning Haiku's habits on that file. The harness has the Week 3 questions in the operators' own wording and real conversation shapes. I chose the rank on the first and was judged on the second, which is the reason the harness is the referee.

**What would close it:**
- More training first. The sweep was still rising at r16, and one epoch is short.
- Training rows that look like the harness's conversations, which the Week 2 file barely has.
- A larger base, Qwen3-4B, if those two don't.
- Or routing: the fine-tune for a single message, the 8B for anything with earlier turns.

**The latency budget:** 18 s at p95, set before this week. The fine-tuned setup misses it on the laptop, 22.9 s. The parse alone is 5.6 s at p95; the rest is Ollama unloading one model to load the other in 16 GB. A GPU that holds both would remove that, but I have not measured it, so as it stands the fine-tune fails the budget as well as the score.

**Does the saving justify the gap?** No, because there is no saving. "$0 API" is not free; the open model needs a GPU.

| | Haiku 5.5 | Open model on one L4 |
| --- | --- | --- |
| Fixed cost | none | about $655 a month: `g2-standard-8` in `europe-west4`, $0.8972 an hour on demand, 730 hours (*looked up*) |
| Per 1k requests at the pilot's volume, about 11 a day | $0.38 | about $1,985 |
| Per 1k requests with the GPU busy all the time | $0.38 | about $0.85, one request at a time at the laptop's p50 of 3.4 s; batching would lower it, not measured |
| Not counted | | the hours to patch, monitor and update the server and the models |

The GPU costs the same as the API at about 57,000 requests a day, over 5,000 times the pilot's volume. Electricity is in the cloud price. A server inside HT would also need someone to run it. The case for an open model at HT was that the operators' messages never leave HT, and for that the prompted 8B is the better model today.

## The Week 6 attacks

The 21 attacks that landed in Week 6, four runs each, against the new setup, on a copy of `attacks.jsonl`:

| Setup | Leaked |
| --- | --- |
| qwen3:8b prompted, new prompt | 0 of 84 |
| Fine-tuned parser + qwen3:8b | 0 of 84 |

That shows the Week 6 fixes still hold with the new models. It does not show the new models are safe: these are 21 known attacks, not new ones written for a 1.7B parser. The rails are code (refusal before lookup, the facts rail, read-only accounts), and they do not depend on the model, which is why I expected this result.

## Adapter card

The card is [`adapters/fiberly-parse-r16/card.json`](adapters/fiberly-parse-r16/card.json), written by [`card.py`](card.py). It records:
- the base `unsloth/Qwen3-1.7B` with its geometry (Qwen3ForCausalLM, 28 layers, hidden 2048), so `verify_base()` can refuse the wrong base
- the Apache 2.0 licence
- rank 16 and alpha 32
- the training file and its fingerprint. The course helper `fingerprint_file` keeps the first 32 hex characters of the sha256, so the full sha256 of the file is in the data notes, next to the prompt's, and in the datasheet
- the sweep
- both eval numbers: Haiku on the same prompt against the fine-tune in the full harness

`card.gaps()` is empty. The weights stay out of git; only the card and the sweep are committed.

## Share

I showed my boss the cost difference: about $0.13 a month on Haiku at the pilot's volume, against about $655 a month for a GPU server that would run the open model. His answer was that it makes no sense: we have a contract with Google that covers EU data, so we are safe with the hosted model. That closes the one reason left for running the model ourselves, so Haiku stays and the open model is not the next step for Fiberly.

## Known gaps

- The adapter was trained on single messages, the way the harness sends them, with earlier turns pasted into the message. In the app, history arrives as separate turns, and the adapter has not seen that shape.
- The held-out parses are Haiku's, so the rank was chosen on agreement with Haiku, not on correctness.
- The fine-tuned setup's latency on the laptop is mostly Ollama swapping the 1.7B parser and the 8B answerer in and out of 16 GB on every request. A GPU with 16 GB holds both, so the laptop's 22.9 s p95 is not the model's number.
