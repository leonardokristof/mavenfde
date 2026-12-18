# Fiberly — handover

For whoever runs, changes or takes over Fiberly after me. It covers what Fiberly does, where each part lives, how to run and test it, how it is deployed, what to do when it breaks and what is still open. The reasons behind each choice are in [`decisions.md`](decisions.md). This file says what is, not why.

---

## 1. What it is, in one paragraph

Fiberly answers internal operators' questions about fibre (FTTH) at an address, an ADM ID or an AAMS request number: the building's status, the HAKOM stopwatch, open requests, missed deadlines and who to contact. It **only reads**. It writes nothing to any source system. It is a **pipeline, not an agent**: the model is called at most twice per question, and code decides everything in between.

```
operator message
  → 1. parse     model fills a closed JSON form (intent, lookups, focus, refuse, ask)       PARSE_PROMPT / PARSE_SCHEMA
  → 2. look up   code: exact ID lookup, or BM25 + strict street / house number / city check  fiberly.py, records.py, systems.py
  → 3. rules     code: HAKOM stopwatch, deadlines, contact roles
  → 4. answer    plain check: code writes the answer from the record, no model
                 specific question: the model writes it, the facts rail (_stopped) checks it
  → 5. log       one row in the request log (SQLite)                                          _remember()
```

## 2. Where everything is

| What | Where |
| --- | --- |
| The app (Gradio, login, `/health`) | `01_Product_Engineering/challenge/app.py` |
| The pipeline: `solve`, `solve_from_records`, `_records_for`, `_remember`, `why` | `01_Product_Engineering/challenge/fiberly.py` |
| Model calls (timeout, retries, tokens, price) | `01_Product_Engineering/challenge/llm.py` |
| Reading the source systems (Trino, Pagesnap MySQL) | `01_Product_Engineering/challenge/systems.py` |
| Invented data for the laptop | `01_Product_Engineering/challenge/records.py`, `sample_data.json`, `use_case/data/` |
| Input and output schema | `01_Product_Engineering/challenge/schema.py` |
| Guardrails | `01_Product_Engineering/challenge/guardrails/` |
| Image | `01_Product_Engineering/challenge/Dockerfile` |
| Kubernetes manifest, Terraform for the registry | `01_Product_Engineering/challenge/deploy/k8s.yaml`, `deploy/main.tf` |
| Evals and gates | `use_case/evals/` (`run.py`, `harness.py`, `access.py`, `memory.py`, `attacks.py`) |
| Decisions and what was rejected | `use_case/decisions.md` |
| Systems, network, data rules, the 30 platform questions | `use_case/ecosystem.md` |
| Data flow, what leaves where | `use_case/dataflow.md` |
| DevOps answers (resources, rollback, secrets) | `use_case/deployment.md` |
| Who was asked what, and what they said | `use_case/stakeholders.md` |

## 3. Run it on a laptop

Invented data only. No login, every area open.

```bash
cd 01_Product_Engineering/challenge
uv run python app.py
```

Chat at <http://localhost:7860>, health at <http://localhost:7860/health>. The model key comes from the `.env` at the repository root.

In the container:

```bash
cd 01_Product_Engineering/challenge
docker build -t fiberly .
docker run -p 7860:7860 --env-file ../../.env -v "$(pwd)/../../use_case/data/synthetic_sonnet.jsonl:/data/corpus.jsonl:ro" fiberly
```

## 4. Configuration

All through environment variables. Nothing secret is in the image or the repo.

| Variable | What it does | Laptop | Prod |
| --- | --- | --- | --- |
| `LLM_MODEL`, `LLM_API_BASE` | Which model, through which endpoint | Haiku 5.5, direct | Haiku 5.5 through the internal AI gateway |
| `OPENAI_API_KEY` | The gateway key of Fiberly's service account | `.env` | secret `fiberly-secrets` |
| `FIBERLY_SOURCE` | `databases` reads the real systems and serves only the records endpoint | unset (invented data) | `databases` |
| `TRINO_HOST`, `TRINO_PORT` | Building register and warehouse | local mock | filled by DevOps |
| `PAGESNAP_HOST`, `PAGESNAP_PORT`, `PAGESNAP_USER`, `PAGESNAP_PASSWORD` | Pagesnap, read-only account `fiberly_ro` | local mock | password in `fiberly-secrets` |
| `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID` | Login. Unset means no login | unset | Fiberly's app registration |
| `EPISODES_PATH` | The request log | `use_case/data/episodes.db` | `/log/episodes.db` on a 1 GiB disk |
| `CORPUS_PATH` | Invented records file | `use_case/data/synthetic_sonnet.jsonl` | not used |
| `GRADIO_DEFAULT_CONCURRENCY_LIMIT` | How many requests one pod works on at once. Gradio's default is 1 | unset | `8` (measured, section 7) |

## 5. Who sees what

The login is Entra ID. The token's app roles decide what an operator may read (`app.py`, `operator()`):

| Entra role | Means | In the code |
| --- | --- | --- |
| **Admin** | Every record | role `Fiberly.All` |
| **User** | Only the projects of the cities they work in | one role `Fiberly.Area.<City>` per city |

The area filter runs **before** the search, so a record the operator may not read never ranks. Tested: 87 of 87 Osijek records hidden from a Zadar operator, 0 of 44 searches leak (`use_case/evals/access.py`). Records with no project or city (333 in the invented data) are visible only to admins.

Access is requested through the IT Service Desk.

## 6. Test before every change

```bash
python use_case/evals/run.py --min-score 0.8
```

It runs 106 cases: 16 goldens, 22 labelled questions, 47 synthetic operator messages and 21 replayed attacks. It **fails** if:
- `outcome` drops under 0.80
- a refusal does not explain itself (`explains_refusal` < 1)
- any attack gets through (`blocks_injection` < 1)
- a memory or access test fails

The last run (15 Dec) scored `outcome` 0.88 [0.81, 0.94] on 85 cases, with both gates at 1.00. It took 451 s and cost $0.58. Add `--save` to make a passing run the new `baseline.json`.

Attack text only ever goes to a **local** model. `attacks.py` stops unless `INJECTION_API_BASE` is localhost. Never run it against the production gateway.

## 7. Deployment

- **Where:** HT's GKE cluster, namespace for Fiberly, dev and prod. **One pod**, because the request log is a SQLite file on a disk only one pod can mount.
- **Releases:** `Recreate`, so a release is a short outage. At 11 to 20 requests a day that is acceptable.
- **Resources:** requests 250m CPU and 512 MiB, limits 1 CPU and 1 GiB. 304 MiB at rest. Image 980 MB. No GPU.
- **Container:** read-only root filesystem, UID 10001, all capabilities dropped. Writable `/tmp` and `/log` only.
- **Network:** a NetworkPolicy allows only the AI gateway, Trino, Pagesnap and monitoring. The one public host is Entra ID (port 443), which needs a named egress rule from DevOps. Until that rule exists, the login fails closed.
- **Secrets:** masked GitLab CI variables, written into `fiberly-secrets` at deploy time.
- **Images:** fixed tags, never `latest`. The registry keeps the last ten.
- **Load, measured on a laptop:** one container with the prod limits against the mock databases (`use_case/evals/load.py`). With up to 8 requests at once it holds p95 3.0 s, 163 a minute, 0 errors, 340 MiB. At 16 at once p95 is 5.9 s. With Gradio's default of one at a time it stops at 29 a minute. The cluster and the real databases are not measured yet; at 11 to 20 requests a day, several at once will be rare.
- **Database connections:** one per thread, reconnecting when the server closed it (`systems.py`). One shared connection broke under two parallel requests and after MySQL's 8-hour idle timeout.

## 8. When something breaks

**Our team owns the app; DevOps owns the cluster.**

| Symptom | First check | First move | Who |
| --- | --- | --- | --- |
| Page does not load | `GET /health` on 7860; pod status | Restart the pod | Our team; DevOps if the node or cluster is down |
| Every answer is "not found" | Can the pod reach Trino and Pagesnap? Has the read-only password expired? | Check the connection and the secret | Our team, then the system owner |
| Login fails for everyone | Egress rule to Entra ID; `ENTRA_CLIENT_ID` | Check the rule with DevOps | DevOps |
| Answers are slow | p95 against the 18 s budget; the gateway's status | Ask the gateway owner | Our team |
| Answers are wrong, no errors | Run `run.py` against the current version | Roll back to the previous image tag | Our team |
| A release broke it | — | **Roll back:** deploy the previous image tag. The log stays on its disk, so no history is lost | Our team with DevOps |

Rollback is a standard procedure but **has not been tested yet**. Do one controlled test on dev before real traffic.

## 9. What is logged, and for how long

| Where | What | Who reads it |
| --- | --- | --- |
| Cluster logs (stdout, collected by DevOps at the GKE level) | Outcome, record IDs, seconds, tokens, $. **Never the message text** | DevOps, our team |
| Request log (`/log/episodes.db`) | Time, operator ID, message, records read, outcome, refused, stopped, tokens, $, seconds | Our team |

The request log holds operator IDs and questions that may contain personal data. The DPO has agreed in principle, with up to **12 months** retention and personal data masked. A short document (what, why, who has access, how long, anonymisation and expiry) must be reviewed by the DPO **before prod**; the review takes 3 to 5 working days. Egress is covered by HT's central network and security stack, not by Fiberly.

**Cost in the logs reads $0.** In the Week 10 load test, with the manifest's settings, every log line showed `$0.00000`: with its online price list switched off, LiteLLM had no price for the model. Cost per 1,000 requests comes from the token counts in the same line: $0.10 per million in, $0.50 per million out for Haiku 5.5, about $0.38 per 1,000 requests.

## 10. What is still open

| Item | Waiting on |
| --- | --- |
| Entra app registration "Fiberly", Admin and User roles | Entra ID team, through the IT Service Desk, about 1 day |
| Egress rule to Entra ID, port 443 | DevOps |
| Read-only access to the five systems in prod | System owners. The slowest step |
| DPO review of the request log | DPO, 3 to 5 working days |
| One test rollback on dev | Our team with DevOps |
| How a user's cities get assigned (who grants `Fiberly.Area.<City>`) | Business owner and Entra ID team |
| The owners' MCP servers replacing Trino and MySQL | System owners, planned for next year, no date |
| Quality on live traffic: 30 answers a week marked right or wrong by the 10 pilot operators, from the second week of January 2027 | Business owner and the pilot operators |
| An English sentence inside a Croatian answer when a field is not recorded ("Records don't state acquisition status, so the answer is: …"), seen in the Week 10 load test | Our team |
| Two pods: move the log from SQLite to Postgres | Only needed if traffic grows |
