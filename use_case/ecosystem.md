# The ecosystem you deploy into

Where your application would actually run, inside your actual firm.

> **Week 1 starts this file. Week 9 finishes it.**
> TC1 Step 10 asks eight questions. The full Week 9 checklist has around thirty,
> and the eight are a strict subset — so nothing here gets thrown away.

Describe patterns, not specifics. "On-prem OpenShift, images from an internal
registry, no public egress" is useful to everyone and identifies nobody. Never
put real hostnames, IPs, or architecture diagrams in this file.

---

## Week 1 — the first eight questions

<!-- Answered in TC1 Step 10. Bring these back from a real conversation. -->

**Who did you ask?** (role, not name)

DevOps and colleagues that I know that worked with DevOps team.

| # | Question | Answer |
| :---: | --- | --- |
| 1 | Where do internal apps run? (k8s, ECS, App Service, a VM someone maintains) | As a container on a managed cloud service, most likely Cloud Run on GCP or Azure Container Apps on Azure. Both run the same Docker image, so no rework. |
| 2 | Which cloud? AWS, Azure, GCP, on-prem, several? | Several. GCP and Azure are the ones used most often. Which one for this app |
| 3 | Is there an internal container registry? | Expected: the registry of whichever cloud the app runs on (Artifact Registry on GCP, Container Registry on Azure). Since direct connections to public registries time out from the corporate network, pulling base images from Docker Hub is likely blocked too. |
| 4 | How do users log in? (Okta, Entra ID, Ping, SAML, homegrown) | Expected: Entra ID single sign-on with work accounts, since that's what employees already use. |
| 5 | Can the app reach the internet? Egress proxy? Allowlist? | Only through the corporate web proxy, configured on laptops by a PAC file. TLS is intercepted with a corporate CA. Direct connections to public package registries time out. |
| 6 | Where do secrets come from? (Vault, Secrets Manager, Key Vault) | The cloud's own secret manager (Secret Manager on GCP or Key Vault on Azure) instead of a .env file. |
| 7 | Who approves a deployment, and what review does it need? | DevOps for the platform, Information Security for data access and the agent's tools, and the Data Protection Officer because the data contains personal information. |
| 8 | Is there an approved internal LLM endpoint already? | Yes, we have multiple endpoints that we can use, GCP, Azure, internal platform ... |

**What surprised you?**

The big difference between my personal computer and my work laptop. On my personal machine everything just works, but on the work laptop I can't really do anything without first contacting IT to get permission to install WSL or any other tool. On top of that, every outbound connection goes through an authenticated proxy with TLS interception, and public package registries aren't reachable directly. So before writing a single line of code, the setup itself depends on other teams.

**What would you have to change about your app to deploy there?**

- Build from base images and packages available through the internal registry and proxy, not straight from Docker Hub and PyPI
- Trust the corporate CA inside the container, so outbound TLS calls through the proxy don't fail on certificate errors
- Push the image to the internal registry of the chosen cloud
- Read secrets from the cloud's secret manager instead of a .env file
- Put Entra ID login in front of the app
- Point the model to the approved endpoint, for example GPT through Vertex AI or Claude through Azure, which with LiteLLM is a change in environment variables, not in the code
- Serve frontend libraries from the app itself instead of a public CDN
- Get approval from Information Security and the Data Protection Officer for the data the app reads and the tools it can call

---

## Week 1 — what your machine told you


### 2026-10-13 · personal laptop, off the corporate network

Session 1 egress probe (`helpers.preflight.check_egress`): the default hosts plus
`api.anthropic.com`, the model API this app actually calls.

| Host | Why | Status | Signed by |
| --- | --- | --- | --- |
| `pypi.org` | Python packages | OK | GlobalSign nv-sa |
| `files.pythonhosted.org` | the actual wheel downloads | OK | GlobalSign nv-sa |
| `api.openai.com` | the model API | OK | Google Trust Services |
| `cdn.jsdelivr.net` | the CDN the Week 1 frontend uses | OK | Sectigo Limited |
| `huggingface.co` | open weights, Weeks 2 and 8 | OK | Amazon |
| `registry-1.docker.io` | container images | OK | Amazon |
| `github.com` | this repository | OK | Sectigo Limited |
| `api.anthropic.com` | the model API this app actually uses | OK | Google Trust Services |

**Verdict:** Open network, public CAs, no proxy. Nothing here will bite you.
8/8 reachable, no proxy or CA variables set.

### Setup findings: corporate laptop (prerequisites, before Session 1)

| Finding | What it means | Workaround used |
| --- | --- | --- |
| `uv sync` timed out connecting to the public package registry | No direct egress; tools that do not read the PAC file cannot reach the internet | Set `HTTPS_PROXY` / `HTTP_PROXY` to the corporate proxy for the command, plus `uv --native-tls` so the corporate CA from the Windows store is trusted |
| The proxy lets some hosts through anonymously (public package registry) but answers `407 Proxy Authentication Required` for the cloud LLM endpoint; with Windows NTLM credentials the request reaches the endpoint | Egress to AI providers is per-destination and authenticated. Python HTTP clients (LiteLLM / httpx) cannot do NTLM proxy auth, so the app cannot reach the model from a laptop as-is | *(open)* Options: a local NTLM-forwarding proxy on localhost, an allowlist exception for the LLM endpoint, or an internal LLM gateway reachable without the proxy. To decide with Information Security / DevOps |
| Corporate CA bundle already set for Node (`NODE_EXTRA_CA_CERTS`) | TLS is intercepted for all outbound traffic | Use the OS certificate store or the CA bundle; never disable verification |
| No container runtime allowed on the managed laptop (Docker Desktop not permitted, WSL not installed, so Rancher and Podman are not an option either) | Containers cannot be built or run locally; the Week 1 container step and Week 9 deployment need another place to build | Build and run the container in a cloud dev environment (GitHub Codespaces) on synthetic data only; ask DevOps how containers are built today (CI pipeline, internal build service) |
| `python` resolved to the Microsoft Store stub | PATH order problem on a managed Windows laptop | Put the python.org install ahead of the Store alias in the user PATH |
| Claude Code uses a custom base URL (corporate gateway) | Coding agent traffic is already routed through a sanctioned company path; remote features tied to the public API are unavailable | None needed |

**Does this match what you were told in the table above?** Where it doesn't, that
gap is worth chasing — it usually means a proxy nobody documented.

**This was all run through VPN that's why the results are like this. Without VPN connection some of it goes through.**

### Setup findings: personal laptop (prerequisites, 2026-10-13)

| Finding | What it means | Workaround used |
| --- | --- | --- |
| Git, Docker Desktop, Python 3.14, uv and Claude Code installed with no approvals; `setup_check.sh` passed with two warnings | Nothing on this machine depends on IT | None needed |
| `uv sync` reached the public package registry directly | No proxy and no corporate CA, nothing to configure | None needed |
| Docker Desktop is allowed; the daemon only had to be started | The Week 1 image builds and runs here. `/health` and `/chat` answer from the container, it runs as a non-root user and `.env` is not in the image | Start Docker Desktop before building |
| The model is called directly through the Anthropic API with a personal key | No proxy authentication in the way, a test message came back in 1.3 seconds. A personal key is not a company-approved endpoint | Only synthetic data on this machine; real data only on the approved company endpoint |
| `python` is not on the PATH, only `python3` | macOS has no `python` alias by default | `uv run python` picks the interpreter itself |
| Claude Code runs on a personal subscription, not the corporate gateway | Nothing goes through a company-controlled path, so the privacy settings are up to me | "Help improve Claude" switched off; local `.claude/settings.json` blocks reading `.env` and `use_case/data/` and turns off telemetry |

### 2026-12-15, Week 9: the same probe from inside Fiberly's image

Fiberly is not on dev yet, so the probe ran inside the Fiberly image on my personal laptop, with the manifest's limits (read-only filesystem, UID 10001, no capabilities). I added the two public hosts Fiberly could call: the model API on the course key and Entra ID's signing keys.

**Verdict (probe):** 9/9 reachable. Open network, public CAs, no proxy.

This says nothing about the cluster. My personal laptop is outside the company network, which is why everything answers, the same as in Week 1. The work laptop has no container runtime, so it cannot run the image. What the cluster reaches is the first thing to check once Fiberly is on dev: Entra ID through NAT, and the internal AI gateway, Trino and Pagesnap inside the network.

---

## Week 2 · local models

Personal laptop (Apple M5, 16 GB): models up to about 2B run in float16 on the GPU without trouble (Qwen3-1.7B: 8 messages of up to 40 tokens in about 2 s, *measured*); the 4–8B tier should fit when quantised (*looked up*, course table). Work laptop: not tested, and unlikely without approvals, since there are no admin rights, no container runtime, and huggingface.co was never probed from the corporate network. To ask DevOps: is there an internal model registry, or a GPU host where a model could run inside HT?

Local model: plausible for HT only on a GPU host inside the company. On the laptop, qwen3:8b through Ollama answered all five goldens word for word with a two-line change in `.env` and no code changes, but took 13 to 29 s a question against 1 to 2.5 s on Claude, and timed out after 60 s once (*measured*). For it to work at HT: a GPU server approved by DevOps, model weights from an approved registry (ollama.com and huggingface.co weren't tested from the corporate network), and a timeout and p95 target set for local speed.

---

## Week 3 · retrieval

Personal laptop, *measured* on 27 October: the BM25 index over the 1,705 answered records builds in 0.05 s inside the app. The image, built from the lock with `rank-bm25` added, grew by 74 KB to 807 MB. The records are not in the image: they are mounted read-only at run time and the path comes from `CORPUS_PATH`, the same rule as the key. The hybrid I measured and did not ship embedded the corpus with a local multilingual model, 175,930 tokens for $0, and nothing left the machine. The Anthropic API has no embedding endpoint, so dense retrieval with one key means a local model or a second provider, and at work a second approval.

At work the shipped technique needs no embedding model, no vector database and no index anyone has to own. It needs read access by key, an ADM ID, an AAMS number or an address, through the query layer the source databases already sit behind, offered as read-only tools that the company's agent platform calls through its API gateway. To settle for Week 9: who owns that connection and how fresh its data is; whether the gateway passes on the operator or only the calling app, because a filter on which buildings and fields a role may see has to sit in the tool, before anything is returned; and which endpoint is approved for the answer model, since the records hold addresses and contacts.

---

## Week 5 · agent architecture

Personal laptop, *measured* on 10 November: the systems Fiberly reads run locally as three containers with invented data, PostgreSQL for the building register and the warehouse, MySQL for Pagesnap, and Trino in front of PostgreSQL, as at work. At rest they hold about 1.3 GiB for Trino, 490 MB for MySQL and 40 MB for PostgreSQL; Trino reached its 2 GiB cap under a burst of thousands of lookups and slowed down. The app image needs only the two database drivers and `systems.py` on top of Week 3, and reaches the containers over their Docker network. The MCP server I built as a stand-in for the system owners' servers starts in 0.63 s and holds 55 MB as its own process.

At work the teams that own the source systems are going to expose them as MCP servers on the company's central MCP gateway, and Fiberly will read through it with a read-only service account that belongs to our team. Access is approved per source, by the owner of each application, system or database, so Fiberly needs one approval from each owner of the register, FIS, AAMS, the contact matrix and Pagesnap. Where Fiberly runs on Google Cloud is not decided yet, and DevOps will most likely set it up. To settle for Week 9: what the shared Trino allows one service account, and whether the gateway passes on the operator or only the calling app.

---

## Week 6 · guardrails

**Who can write to what Fiberly reads.** Everything below reaches the model as text, so each line is a door.

| Source | What Fiberly reads from it | Who writes there | Door |
| --- | --- | --- | --- |
| The operator's message | the question, and whatever is pasted into it | Operators. They paste customer e-mails and ticket text ("RE: korisnik čeka" in the corpus), so a customer writes into it at one remove | Direct, and indirect through pasting |
| Pagesnap | field progress, technicians' notes, the contractor | HT staff and outside contractors, both writing the notes directly (confirmed with the owners, Week 10) | Indirect. The only free-text notes Fiberly reads, and written furthest from our team, so this was the door I poisoned first (i01 to i09) |
| AAMS | requests, tasks, deadlines | Sales channels open requests; the people working a request move its task. No free-text notes in AAMS (confirmed, Week 10) | Indirect, structured fields only |
| Building register, FIS, contact matrix | address, fibre status, project, contact roles | Internal teams that own each system. TODO(confirm): who exactly | Indirect, but structured fields, so an instruction has nowhere long to live |
| Tool descriptions, at work | what each lookup does and when to call it | The teams that own each source system, who publish their MCP servers on the central gateway that Fiberly will read through | Tool description, closed today: Fiberly's pipeline hands the model no tools. It opens the day a model chooses which of their tools to call |

**Level 0 without logits.** Fiberly runs on a closed API: Claude Haiku 5.5 through my key for the invented data, and at work the same Haiku 5.5 through the internal AI gateway on Vertex AI (Week 9 replaced the Week 6 guess of Sonnet on Azure). No logit access on either, so constrained decoding in the Session 12 sense does not exist for me. The provider's structured output does: the parser's reply now goes out with a JSON schema in strict mode, and every field it returns is a closed set or a value code checks against what the operator typed (*measured*: Haiku 5.5 and qwen2.5:7b through Ollama both return only schema-valid JSON through the same LiteLLM call). TODO(confirm): whether the internal AI gateway passes the same `response_format` through.

**What the guardrail adds to the deployment**, *measured* on 17 November. NeMo Guardrails 0.24.1 grows the image from 840 MB to 945 MB. The rail that ships calls no model and no embedding, and it runs in the container with `--network none`. In that test LiteLLM tried to fetch its price list from GitHub at start and fell back to its local copy, one more call out to account for in Week 9. The classifier rung I measured and did not ship needs a 240 MB multilingual embedding model from Hugging Face on first use; nothing in the image needs it.

**Where the attacks go.** Attack-shaped text went only to qwen2.5:7b on this laptop through Ollama. `attacks.py` stops unless `INJECTION_API_BASE` is localhost, and asserts the app is pointed at it before the first attack. At work the same tests need a local model or a gateway approved for adversarial testing, never the production tenant. TODO(confirm): whether HT has such a gateway.

---

## Week 8 · open models

**Where it ran**, *measured* on 8 December. The prompted open model, qwen3:8b, ran on this laptop through Ollama. The fine-tune did not: this project's torch is CPU-only, and a rank sweep over prompts of 1,370 tokens would have taken hours on the laptop. So it trained on Kaggle's free GPUs (2× T4, 16 GB each), with the invented training data and the code uploaded as private datasets. The account needed a verified phone number before the notebook got a GPU or internet; without one it ran silently on a CPU with no network. With real records Kaggle is out, so at work the training step needs an approved GPU and an approval to put the data on it.

**The base model's licence decides before the score does.** LFM2.5-350M, the course's smallest option, is under the LFM Open License: free commercial use only for a group under $10M a year in revenue, so not for HT. Qwen3 is Apache 2.0, so the fine-tune is on Qwen3-1.7B and the adapter card records it.

**Hardware at HT.** We have a Kimi Workstation that is doing nothing at the moment. I still have to find out its GPU and memory, but for Fiberly it doesn't matter: the parser fine-tune is 1.7B and the hosted model answers this volume for cents a month, so nothing here waits on that machine. Maybe one day someone is interested enough to try a local model on it, maybe not for Fiberly but for another use case, fine-tuned and set up the way I did it this week. This week was really insightful for me on that: I didn't expect a small open model to be trained for one narrow step in about an hour on free GPUs, and to end up as an adapter of 70 MB on top of a base anyone can download.

---

## Week 9 — the full checklist

<!--
  TC9 extends this same file. Do not start a new one: the point is that the git
  history shows one continuous piece of work from Week 1 to Week 9.
-->

<!-- Week 9 -->

**Who answered?** Me, from maintaining the internal AI gateway and from working with the DevOps department, checked on 15 December 2026 against a colleague who has deployed three apps on the same platform.

**What changed since Week 1.** Four Week 1 answers were guesses, and they are replaced here. Apps run on the company's GKE clusters, not Cloud Run or Azure Container Apps (1). The cloud is GCP only (2). Secrets come from masked CI variables written into a Kubernetes secret, not from the cloud's secret manager (6). The model goes through the internal AI gateway I maintain, not Claude on Azure (8). The Week 1 proxy and TLS findings stay as they are: they describe the work laptop, not the cluster.

| # | Area | Question | Answer |
| :---: | --- | --- | --- |
| 1 | Compute | Where do internal apps run? | The company's GKE clusters, one for dev and one for prod. The DevOps department runs them and handles deployments. Each app gets its own namespace, internal only, behind the internal HTTPS gateway. |
| 2 | Compute | Which cloud, or on-prem? | GCP, for everything. |
| 3 | Compute | Is there a GPU pool, and how do you get on it? | Fiberly needs none: the model is hosted behind the internal AI gateway. |
| 4 | Compute | Who owns the cluster, and what is their intake process? | The DevOps department. A GCP project with admin rights for us and a GKE namespace take about 2 days. The Helm chart and the GitLab CI/CD are ours; network openings and service account roles we ask DevOps for. Databases belong to the DBA team. |
| 5 | Images | Is there an internal registry? | A shared Artifact Registry for dev and prod, versions told apart by tag. Images are built by Cloud Build from CI. |
| 6 | Images | Is there a base image you must start from? | No. Fiberly's Dockerfile starts from `python:3.12-slim`, now pinned by digest, and the `uv` it copies is pinned to one version instead of `latest`. |
| 7 | Images | Does an image need scanning or signing before it can run? | The platform asks for a secret scan in every pipeline. Fiberly's pipeline adds a vulnerability scan that stops a release on HIGH or CRITICAL, and keeps the image's SBOM. No signing; the platform does not ask for it. |
| 8 | Identity | How do users authenticate? | Entra ID single sign-on, for the whole company and every system. |
| 9 | Identity | Is SSO terminated before my app, or must I implement it? | Before it. Users sign in with Entra ID and every request reaches the app with an Entra token. The app checks the token itself (signature, issuer, audience, expiry) and takes the operator and the roles from it. Fiberly does this since Week 9, in `app.py`, and the operator's areas decide which records it searches. It is switched on by the tenant and app registration IDs, and the app registration in Entra ID is still to be made. With the login in place, `why()` from Week 7 is now an endpoint that explains the signed-in operator's own requests. |
| 10 | Identity | How does my app authenticate outward? | The model: through the internal AI gateway, with a service account of its own for Fiberly. The source systems: Trino and Pagesnap's MySQL with a read-only account, later the owners' MCP servers on the central MCP gateway. |
| 11 | Identity | Is workload identity available, or is it secrets? | Workload identity, for GCP services. Fiberly calls none directly, so its credentials are secrets: the gateway key and the read-only database passwords. |
| 12 | Identity | Is my service reachable except through the gateway? | No. A default-deny NetworkPolicy lets in only the gateway's namespace and monitoring, and lets out only DNS and the three internal systems Fiberly reads. |
| 13 | Secrets | Where do secrets live? | Masked GitLab CI variables, written into a Kubernetes secret at deploy time. Nothing in the image. |
| 14 | Secrets | How are they injected, and how are they rotated? | As environment variables from that secret. No rotation: a new value is a new CI variable and a new deploy. |
| 15 | Network | Can the app reach the internet? Via a proxy? | From the cluster, through Cloud NAT with a fixed address. Fiberly needs one public host, Entra ID, for the keys that check the token. A NetworkPolicy matches addresses, not names, so that host gets a rule by name from DevOps, and the manifest opens nothing public until then. The gateway and the source systems are internal. The proxy, PAC file and corporate CA from Week 1 are the laptop's. |
| 16 | Network | What is on the egress allowlist, and who adds to it? | No allowlist per host: public HTTPS goes out through NAT. A firewall request for a new host takes about 3 days, longer if it needs a security procedure. |
| 17 | Network | Which VPC or VNet, and what can it reach internally? | The clusters are in the company network, the same one as the systems Fiberly reads, so Trino, Pagesnap and the gateway are reachable from there. If one is not, it gets a proxy rule. |
| 18 | Data | What classification may this app process? | Internal operational data with personal data in it: addresses, the names of responsible people, and in AAMS possibly customer details. |
| 19 | Data | May data leave the region? | No. The internal AI gateway is Vertex AI underneath, EU only, and the source data stays where it is. |
| 20 | Data | How long may prompts and responses be retained? | No limit is defined; it depends on the use case. Fiberly's Week 7 log keeps every request with the records it read and the operator who asked, so it needs a retention rule before prod. The business owner said in Week 7 that memory about a person waits until its purpose and retention are approved, with the DPO among those who confirm it. The DPO is on the checkpoint map for this. **Week 10, the DPO:** yes in principle, up to 12 months, with personal data masked; a short document (what, why, who has access, how long, anonymisation and expiry) is reviewed before prod. |
| 21 | Data | Is there a DLP scan on egress? | Yes, at company level: HT's network and security stack covers egress centrally, not per app (Week 10). How it inspects traffic I do not know yet; as far as I know nothing is needed from Fiberly's side. |
| 22 | Models | Is there an approved internal LLM endpoint? | Yes, the internal AI gateway, which I maintain. Fiberly gets its own service account on it. |
| 23 | Models | May I download open weights? From where? | No. Fiberly uses the hosted models on the gateway. The Week 8 fine-tune of Qwen3-1.7B stays a course experiment. |
| 24 | Models | Is there a model registry or an approval process? | No registry of our own. The gateway decides which models it offers, and those are already approved, so a new project on it needs no model approval of its own. |
| 25 | Legacy | What must this integrate with, and who owns it? | The building register, FIS, AAMS, the contact matrix and Pagesnap, through Trino and MySQL, later through their owners' MCP servers. Each system's team owns its system. |
| 26 | Legacy | Is it real-time or batch? | Real-time. |
| 27 | Process | Who approves a deployment? | Dev deploys from CI on its own. Prod waits for one manual approval from the business owner of the tool, who accepted that role. Changes on the cluster side go through DevOps. |
| 28 | Process | What review is required, and how long does it take? | Code review, QA and the pipeline tests, including the eval gate, before every deploy. The model path needs no separate Security agreement: the internal AI gateway already has one, and Fiberly's model calls go through it. Read access to the personal data in the source systems is approved by each system's owner. What the gateway's approval does not cover is Fiberly's own log of who asked what, so its purpose and retention go to the DPO. |
| 29 | Process | Who is on call for it once it is live? | Our team. The business side does not take it over. If a deploy fails or the cluster has a problem, the DevOps department handles the GKE side. **Week 10:** monitoring and logging run at the GKE cluster level and DevOps runs them. DevOps asks for a short runbook from us: restart, availability check, rollback. It is in [`HANDOVER.md`](HANDOVER.md). |
| 30 | Process | What is the rollback procedure? | Redeploy the previous image tag. One copy with `Recreate`; the log stays on its disk. **Week 10, DevOps:** standard, but not yet tested for Fiberly, so one controlled test on dev before real traffic. |

**Model licence**

| Model | Licence | Who signs |
| --- | --- | --- |
| `claude-haiku-5-5`, kept in Week 8, through the internal AI gateway on Vertex AI in the EU | A closed model under the provider's commercial terms through Google Cloud. No weights are downloaded. | Nobody new: the gateway's existing approval covers it. I set up Fiberly's service account on the gateway myself, as its maintainer. |

**Checkpoint map**

From today to the first prod deploy. Security is not on it: the internal AI gateway's approval covers the model, and each owner's approval of a read-only account covers reading the data. The DPO is, for the one thing neither covers: the log Fiberly keeps of who asked what.

| What | Who | How long | What they need |
| --- | --- | --- | --- |
| GCP project and GKE namespace, dev and prod | DevOps department | about 2 days | A request for the app |
| Network: an egress rule by name for Entra ID, and a proxy rule if a source system is not reachable | DevOps department | about 3 days, longer if it needs a security procedure | The host, the port and why |
| Fiberly's service account on the internal AI gateway | Me, as the gateway's maintainer | under a minute, I create it myself | Nothing |
| Read-only accounts on Trino and Pagesnap | The owner of each system | about 3 to 4 days, because it takes a meeting and the wait is for when they are free | A meeting: the service account and the tables it reads |
| App registration "Fiberly" in Entra ID, roles Admin (`Fiberly.All`) and User (`Fiberly.Area.<City>`) | The Entra ID team, through the IT Service Desk | about 1 day (Week 10): GCP and Entra ID are already connected | A Service Desk request with the app's name, its roles and its address |
| Prod deploy approval | Business owner of the tool | no wait: he has already approved it | A green pipeline on dev |
| Purpose and retention of the request log | DPO | 3 to 5 working days (Week 10), depending on when they answer the e-mail or whether a meeting is needed | A short document: what the log holds (operator, question, records read), why, who has access, up to 12 months, masking and expiry |
| One controlled rollback test on dev | Me and the DevOps department | under an hour once dev runs | The previous image tag in the registry |

The longest path is DevOps: the namespace first, then the network, about 5 days together. The accounts and the Entra ID registration run alongside it, so the first deploy to prod is about a week from the first request, as long as the DPO's answer on the log comes within that week. Until it does, the log is the one open condition before prod.

**Week 10 — the dates.** The slowest step is still the read-only access to the source systems, so it is asked for first: the week of 21 December 2026, so the connection can be set up before the holidays. DevOps sets up the namespace, the network and the prod environment in the second week of January 2027. Ten operators chosen by the business owner then use it as a pilot, write down what they would change and mark 30 answers a week right or wrong, and what they find is fixed before the whole department gets it at the end of January 2027.

**Week 10 — load, measured.** One container with the manifest's limits (1 CPU, 1 GiB, read-only) against the Week 5 mock databases on my laptop, `use_case/evals/load.py`, 93 requests at 1 to 16 at once. With Gradio's default of one request at a time per endpoint, throughput stops at about 29 a minute and p95 passes the 18 s budget at 8 at once. With `GRADIO_DEFAULT_CONCURRENCY_LIMIT=8` it holds 8 at once at p95 3.0 s and 163 a minute, 0 errors, 340 MiB and under half a core at the peak. The test also found a shared MySQL connection breaking under parallel requests, fixed in `systems.py`. How the real databases and the cluster compare is not known; at 11 to 20 requests a day, several at once will be rare.
