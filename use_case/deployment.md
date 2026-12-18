# Deployment handover

Seven answers for the DevOps department. The manifests are in [`01_Product_Engineering/challenge/deploy/`](../01_Product_Engineering/challenge/deploy/). Fiberly is not on dev yet, so the numbers come from the image run on my laptop with the manifest's limits: read-only root filesystem, UID 10001, all capabilities dropped, writable `/tmp` and `/log` only. They are a local check under those limits, not the cluster's numbers.

**What does it need to run?** One container, no GPU. At rest it uses 304 MiB of memory and about 5 percent of a CPU core, and 320 MiB after answering requests. I ask for 250m CPU and 512 MiB, with limits of 1 CPU and 1 GiB. `/health` answered 5 seconds after start. It also needs a 1 GiB disk for the request log. The image is 980 MB.

**Is it stateless?** Not quite. Answers are, but every request is written to the Week 7 log, a SQLite file, so the log sits on a disk only one pod can mount. That is why there is one copy, releases use `Recreate`, and there is no PodDisruptionBudget. A restart is a short outage, and at about 11 requests a day in the pilot that is acceptable. Moving the log to Postgres is the step that allows two copies.

**What is your health endpoint?** `GET /health` on port 7860. It returns `{"status": "ok", "model": ...}`, shows that the process is up and calls nothing.

**Where do secrets come from?** Masked GitLab CI variables, written into the Kubernetes secret `fiberly-secrets` at deploy time: the key of Fiberly's service account on the internal AI gateway, and the read-only password for Pagesnap. Nothing is in the image or the repo.

**How do you roll back?** Deploy the previous image tag. Tags are fixed versions, never `latest`, and the registry keeps the last ten. The log stays on its disk, so a rollback loses no history.

**What is your traffic shape?** 11 to 20 requests a day (Week 10; the pilot had 107, about 11 a day). One answer takes 2.1 s at the median and 4.6 to 5.0 s at p95 on the model (Week 8), against a budget of 18 s at p95. No peak hour has been measured. **Week 10 load test**, one container with these limits against the mock databases: up to 8 requests at once at p95 3.0 s and 163 a minute with `GRADIO_DEFAULT_CONCURRENCY_LIMIT=8`, which the manifest now sets; with Gradio's default of one at a time it stops at 29 a minute.

**What does it call?** The internal AI gateway for the model, Trino for the register and the warehouse, and Pagesnap's MySQL, all internal and in the same network as the clusters. Later the owners' MCP servers on the central MCP gateway replace Trino and MySQL. The one public host is Entra ID, for the keys that check each operator's token. A NetworkPolicy cannot name a host, so the manifest opens nothing public and that host needs a rule by name from you; until then the login fails closed. Gradio's usage analytics and LiteLLM's price list from GitHub are switched off in the manifest, so neither calls out. The frontend loads nothing from a CDN.
