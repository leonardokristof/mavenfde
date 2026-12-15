# TC9 submission: Fiberly

All thirty questions are answered, and one of them, DLP on egress, is unknown. The checkpoint map has the realistic times. The manifests are written for the company's GKE clusters and run in a container with the same limits, the handover answers the seven questions, and the rollout decision is written down. From the recommended items, authorisation in retrieval is built and tested, and the data flow is drawn.

## Where each deliverable is

| Deliverable | Where |
| --- | --- |
| The checklist, answered | [`use_case/ecosystem.md`](../../use_case/ecosystem.md#week-9--the-full-checklist), "Week 9 — the full checklist" |
| The checkpoint map, with elapsed times | Same file, "Checkpoint map" |
| The contacts | [`use_case/stakeholders.md`](../../use_case/stakeholders.md), four rows for Week 9 |
| Manifests adapted for Fiberly | [`01_Product_Engineering/challenge/deploy/`](../../01_Product_Engineering/challenge/deploy/): `k8s.yaml`, `main.tf`, `.gitlab-ci.yml` |
| The egress probe, re-run | `ecosystem.md`, "2026-12-15, Week 9: the same probe from inside Fiberly's image", next to the Week 1 run |
| The seven answers, under a page | [`use_case/deployment.md`](../../use_case/deployment.md) |
| The rollout answer | [`use_case/decisions.md`](../../use_case/decisions.md), Week 9, first row |
| Authorisation in retrieval, with its eval | `decisions.md`, Week 9, second row; the test is [`use_case/evals/access.py`](../../use_case/evals/access.py) |
| Data-flow diagram with the boundaries marked | [`use_case/dataflow.md`](../../use_case/dataflow.md) |

## The checklist

Who answered: me, from maintaining the internal AI gateway and from working with the DevOps department, checked on 15 December 2026 against a colleague who has deployed three apps on the same platform. Where Fiberly's answers differ from his, it is because the app differs, not the platform: Fiberly reads five internal systems, holds personal data, and calls its model through the internal AI gateway instead of Vertex AI directly.

Four Week 1 answers were guesses and are replaced: GKE instead of Cloud Run or Azure, GCP only, secrets from CI variables, and the internal AI gateway as the model endpoint.

The biggest difference from a normal new project: Security and the DPO are not on the map. The gateway already has its approval and Fiberly's model calls go through it, and the personal data Fiberly reads is covered by the read-only access each system's owner approves.

## The manifests

One pod with a 1 GiB disk for the Week 7 log, so releases use `Recreate` and there is no PodDisruptionBudget. The model goes to the internal AI gateway with Fiberly's own service account key; the databases with a read-only password. Both come from masked CI variables. A default-deny NetworkPolicy lets in only the gateway's and monitoring's namespaces, and lets out DNS, the gateway, Trino, Pagesnap's MySQL and HTTPS to Entra ID.

The pipeline has a secret scan, the manifest check, the access test and the eval gate before the build, and prod waits for the business owner's manual approval. `main.tf` is small on purpose: the clusters, the namespace and the network belong to DevOps, so the one resource that is ours is the image repository, which keeps the last ten tags for rollbacks.

Measured on my laptop, with the image under the manifest's limits (read-only root filesystem, UID 10001, all capabilities dropped): `/health` answered 5 s after start, 304 MiB at rest and 320 MiB after answering, and a lookup by ADM ID answered in 1.2 s. Writing to `/app` fails, as it should.

Three things this week found that the template would have shipped:

- **The image did not start.** Since Week 7 `fiberly.py` works out the log's path from its own folder, and in the image there is no folder above `/app`, so it stopped with `IndexError` before serving anything. The Dockerfile now sets `EPISODES_PATH` to the log's disk, creates the user with the manifest's UID, and pins `uv` instead of taking `latest`.
- **The manifest check checked nothing.** `scripts/check_manifests.py` pointed at `S1_From_Container_to_Cluster.py`, a file renamed to S17, and passed with "0 manifest block(s)". It now reads the S17 notebook and Fiberly's `k8s.yaml`, and on a copy with a writable root filesystem and a `latest` tag it fails on both.
- **The gate the template calls did not exist.** The S17 pipeline runs `run.py --min-score 0.8`; `run.py` had no such flag and ignored it. It now fails under that floor, next to the gates it already had.

## Login and authorisation

Every request now brings an Entra ID token, and `app.py` checks its signature, issuer, audience and expiry before anything runs. Tested with tokens signed by a local key: a valid one passes, and a wrong audience, an expired token and no token are refused. The operator's ID goes into the Week 7 log, and `why`, the endpoint Week 7 held back until there was a login, now explains the signed-in operator's own requests and nobody else's.

The token's roles decide what the operator may read. The area of a record is the city in its project name, and the search index is built from the allowed records only, so a record the operator may not read never takes a place in the ranking. `access.py`, with no model: 87 of 87 numbers of Osijek records are hidden from a Zadar operator and found by an Osijek one, and 0 of 44 searches for Osijek records return anything outside Zadar. It is a gate in `run.py` and a job in the pipeline.

## The rollout answer

No canary and no live shadow. At about 11 requests a day, 5% of the traffic needs about a year to reach 200 samples, and all of it 18 days. A change is checked before release instead, by the eval gate on the new version.

The gate run with this week's code, `run.py --min-score 0.8` on 15 December: 106 cases, 0 errors, `outcome` 0.88 [0.81, 0.94] on 85, both gates at 1.00, the four memory tests and the two access tests pass, and the comparison with the baseline passes. It took 451 s and $0.58 ($0.55 of it the judge), which is the price of one deploy.

## What is still open

- The app registration in Entra ID, with the `Fiberly.Area` roles, does not exist yet, so the login is ready in code and off until it does.
- 333 answered records have no project name, so no area, and an operator with an area role does not see them.
- The code logs in to Trino with a user and no password, as the local mock needs. The real read-only account needs its login method added to `systems.py`.
- The probe ran outside the company network, so what the cluster reaches is checked once Fiberly is on dev.
- `python:3.12-slim` is pinned by tag, not digest. Vulnerability scanning and an SBOM come before prod.
- DLP on egress is unknown.
- Placeholders in `<>` in the manifests (hosts, address ranges, the gateway's model name) are filled per environment.
