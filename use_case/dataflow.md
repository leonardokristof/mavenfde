# Data flow

Fiberly on the company's GKE cluster, as the manifests in [`deploy/`](../01_Product_Engineering/challenge/deploy/) describe it. This is the planned deployment, not one that runs yet; the dashed part is later still. Every numbered arrow crosses a boundary, and each one is a question for someone, in the table below. Patterns only: no hostnames.

```mermaid
flowchart LR
    OP["Operator's browser"]
    IDP["Entra ID"]
    GW["Internal HTTPS gateway"]
    subgraph K["GKE cluster, Fiberly's namespace"]
        APP["Fiberly pod (1 copy)<br/>checks the token, filters by area"]
        LOG[("Request log, SQLite on a disk")]
        SEC["Kubernetes secret"]
    end
    AI["Internal AI gateway<br/>(Vertex AI, EU)"]
    subgraph SRC["Source systems, same network"]
        TR["Trino: register, FIS, AAMS, contact matrix"]
        PS[("Pagesnap, MySQL")]
    end
    CI["GitLab CI"]
    AR["Artifact Registry"]
    MCP["Central MCP gateway<br/>(later, replaces 6 and 7)"]

    OP -->|"1 sign in"| IDP
    OP -->|"2 question with token"| GW
    GW -->|"3 only from the gateway namespace"| APP
    APP -->|"4 signing keys, the one public host"| IDP
    APP -->|"5 question and records"| AI
    APP -->|"6 read-only lookups"| TR
    APP -->|"7 read-only lookups"| PS
    APP -->|"8 one row per request"| LOG
    SEC -->|"9 gateway key, database password"| APP
    CI -->|"10 image"| AR
    AR -->|"11 pull"| K
    CI -->|"12 deploy, masked variables"| K
    APP -.->|"later"| MCP
```

| # | Boundary | What crosses | Question for |
| :---: | --- | --- | --- |
| 1 | Browser to Entra ID | The operator's login | Identity: which group gets which `Fiberly.Area` role |
| 2 | Browser to the gateway | The question and the token, on the internal network | DevOps |
| 3 | Gateway to the pod | The same request. The NetworkPolicy lets in nothing else | DevOps: does the gateway check the token too, or only pass it on |
| 4 | Pod to Entra ID | Nothing about the operator: the pod fetches public signing keys | DevOps: a rule by name for this one host, since the NetworkPolicy opens nothing public |
| 5 | Pod to the AI gateway | The operator's text and the records Fiberly found: addresses, statuses, names of responsible people. This is where personal data leaves the namespace | Me, as the gateway's maintainer: what the gateway logs, and for how long |
| 6 | Pod to Trino | Lookups by ADM ID, AAMS number or address, read-only | The owners of each system, who approve the account |
| 7 | Pod to Pagesnap | Lookups by project and building, read-only | Pagesnap's owners |
| 8 | Pod to the log | Every request with the records it read, tied to the operator | The DPO and the business owner: its purpose and how long it may be kept (question 20) |
| 9 | Secret to the pod | Two credentials, as environment variables | DevOps: who can read secrets in the namespace |
| 10 | CI to the registry | The image, after the secret scan and the eval gate | DevOps |
| 11 | Registry to the cluster | The image pull | DevOps |
| 12 | CI to the cluster | The deploy, with the secret written from masked variables. Prod waits for the business owner's approval | DevOps, the business owner |
