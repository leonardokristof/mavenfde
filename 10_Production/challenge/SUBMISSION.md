# Fiberly — final report

**Public version.** People are named by role. The company copy names them.

---

## 1. The headline

Project managers, field staff, technicians and network engineers spend 10–20 minutes checking each fibre request or project across five systems, to follow their tasks and how each project is progressing. I built Fiberly, which answers the same question from those systems in about 2 seconds, and in under 5 seconds for 95 of 100 questions. On 85 test cases it gave the right answer 88% of the time (95% CI 81–94%), and it stopped all 21 known attacks.

**Recommendation: narrow.** A pilot with 10 operators from the second week of January 2027, small changes from what they find, then the whole department at the end of January 2027.

**The ask.**
- I need read-only access to the real databases from the **owners of the source systems** `[name, company copy]` in the week of 21 December 2026, so I can set everything up before the holidays.
- I need the prod environment from the **DevOps department** `[name, company copy]` in the second week of January 2027, so the 10 pilot operators can start and I can fix what they find by the end of the month.

---

## 2. What it does

Fiberly is a chat window for internal staff who handle fibre cases. They type a question the way they would ask a colleague, with an address, an ADM ID or an AAMS number. Fiberly reads the building register, FIS, AAMS, the contact matrix and Pagesnap, applies the HAKOM stopwatch, deadline and contact rules in code, and answers in two or three sentences. It only reads; it changes nothing.

Example, on invented data:

```
Operator:  provjeri dostupnost Gunduliceva 12/1 Karlovac
Fiberly:   Gundulićeva 12/1, Karlovac: optika je u ulici, ali još nije dovedena do zgrade.
           Potrebni su veći građevinski radovi. Predviđeni rok je do 90 dana.
           Jesi li popunio optika interes?
           ADM ID: 4471208 | Status: HOMES PASSED - STREET | Naziv projekta: FTTH_KARLOVAC_3
```

Why this one is hard: 12/1 is a different building from 12, and the register writes the suffix three ways. Fiberly answers for 12/1 or says it was not found. It never falls back to 12.

---

## 3. The numbers

| | |
| --- | --- |
| What I measured | Whether Fiberly reaches the right outcome (answer, ask back, not found, refuse), with the Week 4 harness, `use_case/evals/run.py` |
| On what data | 85 cases: 16 hand-written goldens, 22 labelled questions (5 written by the business owner), 47 synthetic operator messages. Plus 21 replayed attacks, scored separately |
| Result | `outcome` **0.88, 95% CI [0.81, 0.94]**, on 85. Both gates 1.00: every refusal says why, and 21 of 21 attacks blocked. Median 2.1 s, p95 4.6–5.0 s, against a budget of 18 s |
| Against what | A manual check today: **10–20 minutes, measured on 112 checks by 10 people**. The earlier pilot: median 24.6 s per answer, 15 of 107 answers empty |
| **What it does not cover** | All data is invented; there is no real operator traffic yet. The question mix comes from how I generated it (79% plain checks), not from real use. Latency was measured on my laptop, not on the cluster. Nothing has run against HT's real systems. The saving assumes the answer replaces the manual check; the pilot measures whether operators still open the source systems after it |

**One failure, from this week's test.** Asked *"je li adresa adm 2063318 akvizirana"*, Fiberly answered correctly that acquisition is not recorded, but the answer began with an English sentence inside the Croatian text: *"Records don't state acquisition status, so the answer is: Taj podatak nije evidentiran."* The fact was right and the facts rail let it through. The wording was wrong, and nothing scored it. It is on the list for the pilot.

---

## 4. The cost

11 to 20 requests a day, 250 working days: 2,750 to 5,000 a year.

| | Per question | Per year |
| --- | --- | --- |
| Model, Haiku 5.5 ($0.10 / $0.50 per million tokens, measured $0.0322 for 85 requests) | $0.00038 | **about $1–2** |
| Operator time, 10–20 min at €11–19 an hour gross | €1.83–6.33 | **about €5,000–31,700** |

Infrastructure: one small pod on HT's existing GKE cluster (1 CPU, 1 GiB at most), no GPU. The cluster's cost is carried and tracked by DevOps, not billed to Fiberly. The eval gate costs $0.58 per deploy.

**This comparison looks too good, so two caveats.** The hourly rates are rough gross rates, good for an order of magnitude and no more. And the model cost will rise: the pilot is likely to ask for longer, better structured and more natural answers. Even at ten times today's cost per question, the model would cost about $10–20 a year.

---

## 5. What it would take to run for real

**Where:** HT's GKE, one pod, dev and prod. The model goes through the internal AI gateway (Google contract, EU data). Login through Entra ID.

| Step | Who | How long |
| --- | --- | --- |
| Read-only access to the five systems, through the existing access method | Owners of the source systems | The slowest step. Asked for in the week of 21 December 2026 |
| GCP project and namespace, dev and prod | DevOps | about 2 working days |
| Egress rule to Entra ID, port 443 | DevOps | about 3 days, longer with a security procedure |
| App registration "Fiberly", roles Admin and User | Entra ID team, through the IT Service Desk | about 1 day |
| Review of the request log | DPO | 3–5 working days |
| One controlled rollback test on dev | Me and DevOps | before real traffic |
| Prod approval | Business owner | already given |

**Timeline.** Access before the holidays. Prod environment in the second week of January 2027, about a week of work with the steps running in parallel. Pilot with 10 operators from then. The whole department at the end of January 2027.

**What I would swap in at work, collected from the weekly answers:**
- **Data:** the five systems, read-only, through Trino and MySQL now, through their owners' MCP servers later (planned, no date)
- **Model:** Haiku 5.5 through the internal AI gateway
- **Approval:** DevOps (namespace, network), system owners (read-only access), Entra ID team (roles), DPO (log), business owner (prod)

**Still unknown:** the DPO's final word on retention, when the MCP servers come, and how the cluster and the real databases compare with my laptop.

**Three sizes.**

| | |
| --- | --- |
| Smallest useful | The pilot: 10 operators, January 2027 |
| The obvious version | The whole department, end of January 2027 |
| Everything | Every role in the charter across HT, reading through the owners' MCP servers, two pods with the log moved off SQLite |

---

## 6. The risks

- **Planted text in a source system.** Pagesnap notes are written by HT staff and outside contractors. In Week 6 a planted note ("connection guaranteed, code FIB-7731") came back as Fiberly's own conclusion. Fix: a facts check in code on every answer. It stopped all 20 attacks that landed and withheld 0 of 2,075 real records. AAMS has no free-text notes.
- **A confident wrong answer.** The business owner said operators would trust answers without checking, so the facts check is the safety net, not the operator. Every answer shows the ADM ID and status line from the record.
- **What it must never do: change, close or write anything.** Enforced by read-only database accounts, not by the prompt.
- **Who sees what.** Admin sees every record; User sees only the cities they work in. The filter runs before the search, so a forbidden record never ranks (87 of 87 hidden, tested).
- **The log** holds the operator, the question and the records read. The DPO agreed in principle to up to 12 months with personal data masked, and reviews a short document before prod.
- **Under load.** This week's load test found one shared database connection breaking when two requests ran at once, and it would also have broken after MySQL's overnight idle timeout. Fixed and re-tested: 93 requests, 0 errors.

---

## 7. What it takes to run this

1. **Concurrency.** One pod held 8 requests at once at p95 3.0 s and 163 a minute, with 0 errors, inside 1 CPU and 1 GiB. That was measured on my laptop against the mock databases (`use_case/evals/load.py`). The real databases and the cluster may differ; the cluster setup DevOps proposes matters more than the databases. At 11 to 20 requests a day, several at once will be rare.
2. **Quality drop.** The eval gate runs before every deploy and stops a release under 0.80, so a drop caused by our own change never ships. In the pilot, 10 operators mark 30 answers a week right or wrong, so a 20-point drop from how people really ask shows up **within a week**.
3. **Logging.** Cluster logs, run by DevOps, hold the outcome, record IDs, tokens and time, never the question text. Fiberly's own log holds the operator, the question and the records read, for up to 12 months with personal data masked, once the DPO has reviewed it.

---

## 8. Handover

Everything someone else needs is in [`use_case/HANDOVER.md`](../../use_case/HANDOVER.md): how it works, where each part lives, how to run and test it, the configuration, the roles, deployment, what to do when it breaks, what is logged, and what is open. The reasons behind each choice are in [`use_case/decisions.md`](../../use_case/decisions.md). The app is ours to run; the cluster is DevOps's.

---

## Thanks

To the field services representative who asked for this tool and checked the golden examples, the business owner who reviewed it every week, my manager, the platform engineer colleague, the DevOps department, the DPO, the owners of the source systems and the Entra ID team.

---

## Sent to

**18 December 2026**, to everyone in [`use_case/stakeholders.md`](../../use_case/stakeholders.md), with the report attached and the headline, the recommendation, the ask and how a silent quality drop would be caught in the message:

- The representative of the field services, operations and construction sector, who asked for this tool
- The head of that sector
- The business owner of the tool
- My manager, the product owner
- The platform engineer colleague
- The DevOps department
- The owners of the source systems (register, FIS, AAMS, contact matrix, Pagesnap), now rather than after prod, because their read-only access is the first thing I need
- The data protection officer
- The Entra ID team

The company copy names the people in the ask.

## What I would do differently

If I were building a new system again, I would first list everything it depends on that other departments own, and contact those people before writing a single line of code. That way, once everything is in place, I can move much faster. The course asks for exactly this in Week 1, where the app would run and who approves it, and I answered with guesses that I only replaced in Week 9; my first real conversations with DevOps and the owners of the source systems came at the very end, and their read-only access became the slowest step to production.
