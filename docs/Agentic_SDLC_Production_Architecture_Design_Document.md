# Architectural Design Document
## Agentic SDLC Delivery Platform — Production on Azure

| | |
|---|---|
| **Document status** | Draft for Architecture Review Board |
| **Version** | 1.1 — adds Section 9 (Memory Governance), ADR-11/12 |
| **Date** | 8 July 2026 |
| **Classification** | Internal — Restricted |
| **Author** | Principal Enterprise Agentic Systems Architect |
| **Applies to** | Production landing zone (primary: Australia East; DR: Australia Southeast — adjust to regional strategy) |

---

## 1. Executive Summary

This document specifies the production architecture for the Agentic SDLC Delivery Platform: an event-driven, autonomous software-delivery system in which three AI agents — **Coder**, **QE**, and **DevOps** — execute the delivery lifecycle across **Jira, Confluence and GitHub**, under the control of **three mandatory human gates** and a **Gate 0 prompt lock**. The design promotes the proven PoC into a regulated-industry-grade platform with four non-negotiable guarantees:

1. **Zero tolerance for silent failures.** Every asynchronous hop is dead-lettered and alerted; every run has a heartbeat and a watchdog; every run reaches an explicit terminal state that is mirrored back to the Jira ticket. A run cannot vanish.
2. **Strict Responsible AI (RAI) compliance.** A dual pre/post RAI guard (Azure AI Content Safety plus deterministic AST validation) sits on every model call; the three human gates provide the human-oversight control demanded by EU AI Act Article 14-style obligations and NIST AI RMF; PII never enters a prompt by design.
3. **Cost predictability.** Provisioned-throughput (PTU) baseline with metered PAYG spillover, per-run hard token budgets that pause rather than fail, per-agent token rate limits at the gateway, and chargeback tagging down to the story level.
4. **Absolute auditability.** Gate 0 freezes and hashes the exact prompt set per run; every tool call, gate decision and external write is recorded in Azure Confidential Ledger (tamper-evident) with full transcripts in WORM-immutable storage for seven years.

Two architectural mechanisms carry the system and are treated as first-class citizens throughout this document: **webhooks** are the sole orchestration trigger (Section 6), and the **Model Context Protocol (MCP)** is the sole connectivity path between agents and enterprise tools (Section 7). Agents never call Jira, GitHub, Confluence, Databricks or Synapse directly; they call MCP tools through a policy-enforcing gateway, which is precisely where gate enforcement, least privilege and audit are made physically unavoidable rather than merely procedural.

---

## 2. Scope, Assumptions and Non-Goals

**In scope.** Production deployment of the three-agent SDLC loop (story intake → code → PR → QE → UAT → release) across Jira, Confluence and GitHub; the Azure landing zone that hosts it; the medallion analytics plane on Databricks/Synapse; and all governance controls (RAI, cost, audit, observability).

**Assumptions carried from the PoC and corporate context.** Azure is the sole cloud. Synapse and Databricks already operate a medallion lakehouse on ADLS Gen2 and are retained as-is. Jira/Confluence are Atlassian Cloud; GitHub is GitHub Enterprise Cloud. Approvals are surfaced to humans through Microsoft Teams adaptive cards, but decisions are recorded in the system of record (GitHub or Jira), never in Teams. The PoC's LLM Marketplace concept (distinct code / reason / validation models) is retained and implemented as model routing over an Azure OpenAI deployment pool. The Synapse MCP server remains a custom adapter wrapper because no first-party server exists.

**Non-goals.** This document does not redesign the medallion data model, does not cover business-application workloads, and does not extend agent authority beyond the three defined roles. Autonomous merge to a protected branch and autonomous production deployment are explicitly out of scope permanently — those are human acts by design, not a maturity milestone to be unlocked later.

---

## 3. Architecture Principles

**P1 — Events in, evidence out.** The platform is purely event-driven: signed webhooks are the only production trigger (a manual developer trigger exists for re-drive, and it flows through the same ingress). Every action produces evidence before it produces effect.

**P2 — The ticket is the human truth.** Jira is the human-visible source of truth for run status. Any state change of consequence — start, step completion, pause, failure, gate request, terminal state — is written back to the ticket. If an engineer can see it in Grafana, a business owner can see its meaning in Jira.

**P3 — Capability equals allow-listed tools.** An agent *is* its tool allow-list. Authority is not expressed in prompts (which can be manipulated) but in the MCP gateway policy and in Entra ID scopes (which cannot). Defense in depth means the same rule is enforced twice: in the SaaS system (branch protection) and at the tool layer (gateway policy).

**P4 — Trust nothing that arrives over a wire.** Webhook payloads are hints, not facts: the orchestrator re-reads the entity via MCP before acting. Tool outputs (ticket text, wiki pages, PR comments) are untrusted input to the model and pass through Prompt Shields before entering context.

**P5 — Fail loudly, park safely.** There is no failure path that ends in silence. Ambiguity, budget exhaustion and gate timeouts do not fail the run; they *park* it in an explicit, alerted, human-resumable state.

**P6 — Reproducibility is a compliance feature.** Gate 0 freezes the prompt set; model versions, prompt hashes, tool versions and context digests are recorded per run, so any output can be re-derived and defended in front of a regulator years later.

---

## 4. High-Level Architecture

The platform is seven layers read top-to-bottom: events enter, governed autonomy happens in the middle, evidence and insight flow out the bottom. The rendered diagram is delivered alongside this document as `01_Agentic_SDLC_HighLevel_Architecture.mermaid`; the source is embedded in Appendix C.

**Layer 1 — External systems of record.** Jira (stories, workflow, Gates 2 and 3), Confluence (specs), GitHub (code, PRs, Actions, Gate 1). These systems remain authoritative; the platform augments them and never replicates their state as truth.

**Layer 2 — Webhook ingress and orchestration.** APIM terminates and authenticates all webhooks, Service Bus buffers them durably with per-story ordering, and Durable Functions runs one long-lived saga per story that parks at each human gate. Cosmos DB holds run state, idempotency keys and the transactional outbox.

**Layer 3 — Agent runtime.** Azure Container Apps hosts the Scheduler and the three agents, each executing an observe → reason → act loop. The Prompt Engine supplies each call with the frozen three-layer prompt stack (System constitution → Meta playbook/scaffold → User task context) under Gate 0.

**Layer 4 — MCP connectivity.** The MCP Gateway is the single policy enforcement point; behind it sit the Atlassian, GitHub, Databricks and Synapse (custom adapter) MCP servers. One hundred percent of tool calls are authenticated, authorized against per-agent allow-lists, checked against gate state, and audited.

**Layer 5 — Model and RAI.** The RAI Guard (Content Safety Prompt Shields, PII scrub, groundedness, protected-code detection, plus deterministic AST validation of generated code) wraps the LLM Marketplace: an Azure OpenAI deployment pool routed by task class (code / reason / validation), served PTU-first with metered spillover.

**Layer 6 — Data plane.** The platform's own telemetry becomes a first-class medallion citizen: raw events to Bronze, conformed run/step/token tables in Silver, and delivery KPIs (DORA, cost per story, gate cycle time) in Gold, refined by Databricks and served by Synapse.

**Layer 7 — Cross-cutting governance.** OpenTelemetry-based observability with an exhaustive alert catalog, Confidential Ledger for tamper-evident audit, and FinOps controls for token budgets and chargeback.

Overlaying all layers are the three **human gates**, hosted where the humans already work (GitHub for Gate 1, Jira for Gates 2 and 3), surfaced through Teams, and — critically — re-enforced at the MCP gateway so that no prompt-level failure can ever bypass them.

---

## 5. Detailed Azure Architecture

The engineering view is delivered as `02_Agentic_SDLC_Detailed_Azure_Architecture.mermaid` (source in Appendix C). It follows the corporate hub-spoke landing-zone pattern: a connectivity subscription providing Azure Firewall (controlled egress with an FQDN allow-list limited to `atlassian.net` and `github.com`), private DNS zones, ExpressRoute/VPN and DDoS protection; and a dedicated application landing zone spoke in which **every PaaS service is reachable only via private endpoints** — there is no public data path anywhere inside the platform. The single internet-facing surface is APIM's webhook endpoint, which accepts nothing that is not cryptographically verified.

### 5.1 Component Inventory

| Component | Azure service and tier | Purpose | Key production configuration |
|---|---|---|---|
| Webhook + GenAI gateway | API Management, Premium (zone-redundant, VNet-integrated) | Terminate/verify webhooks; front Azure OpenAI with token governance | HMAC/JWT validation policies; replay guard; `llm-token-limit` per agent identity; `emit-token-metric`; PTU-first backend pool with PAYG spillover |
| Event backbone | Service Bus, Premium | Durable, ordered buffering between ingress and orchestration | Queues `q-jira-events`, `q-github-events`, `q-confluence-events`, `q-agent-commands`; sessions keyed on `storyId`; duplicate-detection window 24 h; DLQ on all queues |
| Orchestrator | Durable Functions, Elastic Premium (VNet) | One saga per story; human-gate waits; SLA timers; compensation | `waitForExternalEvent` per gate; durable timers (escalate 24 h, park 72 h); watchdog companion function |
| Run state | Cosmos DB (serverless→provisioned as volume grows) | Run/step ledger, idempotency store, transactional outbox, gate cache | Partition key `/runId`; TTL on idempotency records; continuous backup |
| Agent runtime | Container Apps Environment (internal, workload profiles) | Scheduler, Coder, QE, DevOps agents; Context Assembler | Dapr sidecars; KEDA scale on queue depth; min replicas ≥1 per agent in prod |
| Working memory | Azure Cache for Redis, Premium | Per-run scratchpad for agent loops | Dapr state-store scoping issues run-scoped handles; keyspace `run:{runId}:*`; TTL = run lifetime, purged on terminal state and on park (Section 9) |
| Prompt engine | GitHub repo + App Configuration | Prompts-as-code registry; pinned versions per environment | Semver; eval-gated promotion; Gate 0 freeze + SHA-256 hash at run start |
| MCP plane | Container Apps (snet-mcp): Gateway + 4 servers | Sole agent-to-tool path | OAuth 2.1 via Entra; allow-lists; gate-aware policy; Synapse server is the custom adapter wrapper |
| Models | Azure OpenAI | LLM Marketplace: code / reason / validation deployments | PTU baseline sized from PoC telemetry; content filters on; private endpoint |
| RAI services | Azure AI Content Safety + in-house validators | Prompt Shields, PII scrub, groundedness, protected-code; AST/lint/secret-scan on generated code | Invoked pre- and post-model via APIM policy and agent pipeline |
| RAG index | Azure AI Search | Confluence spec index for L3 context assembly | Indexer with incremental crawl; security-trimmed |
| Identity | Entra ID (workload identities, PIM) | One identity per agent and per MCP server; human roles under PIM | No shared credentials; no secrets in code; federated OIDC for CI/CD |
| Secrets | Key Vault (HSM-backed) | Webhook secrets, SaaS app credentials, signing keys | Rotation automation; access via managed identity only |
| Supply chain | Azure Container Registry + Defender | Signed images, scan-on-push | Cosign/notation signatures verified at deploy |
| Observability | App Insights + Log Analytics + Managed Grafana | End-to-end OTel traces; dashboards; alerting | `traceparent` + `runId` propagated webhook→queue→saga→agent→MCP→SaaS |
| Audit | Azure Confidential Ledger + Immutable Blob (WORM) | Tamper-evident audit chain; full transcripts | 7-year retention; legal hold capable |
| FinOps | Cost Management + APIM metrics | Budgets, anomaly alerts, per-run caps, chargeback | Tags: `runId`, `storyId`, `agent`, `env`, `squad` |
| Analytics | Event Hubs → ADLS Gen2 (Bronze/Silver/Gold) + Databricks + Synapse + Purview + Power BI | Delivery-intelligence lakehouse | Unity Catalog governance; Purview lineage and no-PII attestation |

### 5.2 Network posture

One spoke VNet per environment with subnets `snet-apim`, `snet-functions`, `snet-aca`, `snet-mcp`, `snet-privateendpoints`, and the Databricks injection pair. NSGs default-deny east-west except declared flows. Outbound traffic from the MCP servers to Atlassian and GitHub egresses via Azure Firewall with FQDN allow-listing and TLS inspection exemptions as required by SaaS pinning; everything else is private-endpoint traffic that never leaves the Microsoft backbone. Break-glass operational access is via Bastion only, under PIM activation with justification.

---

## 6. Webhook Orchestration Design

Webhooks are the nervous system of this platform. There is no polling anywhere: polling hides latency, wastes SaaS rate limits, and — worst of all for our zero-silent-failure guarantee — makes "we missed it" indistinguishable from "nothing happened." A webhook-first design makes every stimulus an explicit, logged, replayable event. This section is normative.

### 6.1 Event catalog

| Source | Event | Verification | Queue | Saga effect |
|---|---|---|---|---|
| Jira | Story transitioned to `Ready for Agent` | HMAC secret (REST-registered webhook) or Atlassian Connect JWT | `q-jira-events` | Start new run saga |
| Jira | Gate 2 / Gate 3 transition by a permissioned human | as above | `q-jira-events` | Raise `Gate2Decision` / `Gate3Decision` external event |
| Jira | Comment with directive (e.g. `/agent revise`) | as above | `q-jira-events` | Raise `HumanDirective` event to parked saga |
| GitHub | `pull_request` (opened/synchronize), `pull_request_review` (approved/changes_requested) | `X-Hub-Signature-256` HMAC-SHA256 | `q-github-events` | Progress Coder step; approved review + merge raises `Gate1Decision` |
| GitHub | `check_suite` / `workflow_run` completed | as above | `q-github-events` | QE/DevOps step progression; failures route to remediation sub-orchestration |
| Confluence | Page updated under watched spec space | Atlassian verification as above | `q-confluence-events` | Invalidate/refresh AI Search index; if run in-flight, raise `SpecChanged` (parks run for human confirmation — spec drift is never silently absorbed) |
| Developer | Manual re-drive trigger | Entra-authenticated call into APIM | `q-jira-events` | Re-enter saga at named checkpoint |

### 6.2 Ingress hardening at APIM

Every webhook passes a mandatory policy chain before it may touch the queue: (1) **authenticity** — HMAC-SHA256 signature verification for GitHub and secret-based verification for Atlassian, with signing secrets held in Key Vault and rotated automatically; where a source cannot sign, APIM additionally enforces the published Atlassian egress IP ranges; (2) **replay protection** — delivery timestamp must be within a 5-minute skew window and the provider delivery ID (`X-GitHub-Delivery`, Atlassian delivery ID) must be previously unseen; (3) **schema validation** — payload must match the registered JSON schema for that event type, rejecting malformed or truncated bodies at the edge; (4) **throttling** — per-source rate limits absorb webhook storms (a bulk Jira edit must degrade gracefully, not topple the orchestrator). Rejected deliveries are not dropped: they are logged with reason codes and counted on a dashboard, because a spike in rejected webhooks is itself an incident signal (misconfigured secret, upstream change, or attack).

### 6.3 Trust-but-verify: webhooks as hints

Per Principle P4, a webhook payload is treated as a *hint* that something changed, never as the change itself. On dequeue, the orchestrator's first act is a read-back of the referenced entity through the corresponding MCP server (fetch the issue, fetch the PR). This closes three failure classes at once: forged or tampered payloads (defense in depth beyond HMAC), stale payloads delivered out of order, and provider-side payload truncation. All downstream reasoning uses the read-back state.

### 6.4 Idempotency, ordering and exactly-once effect

Delivery is at-least-once by nature, so effect must be exactly-once by construction. Three cooperating mechanisms achieve this. First, Service Bus **duplicate detection** (24-hour window keyed on delivery ID) suppresses provider redeliveries. Second, a Cosmos DB **idempotency store** records `(source, deliveryId)` and `(runId, stepId, actionHash)` so that both redelivered events and re-executed saga activities become no-ops. Third, **sessions keyed on `storyId`** guarantee per-story ordering — two events about the same story are processed serially, while unrelated stories process in parallel. Outbound writes to the SaaS systems use a **transactional outbox** in Cosmos: the saga commits intent and state in one transaction, and a dispatcher performs the MCP write with idempotent semantics (e.g., comment bodies carry a `runId:stepId` marker that the MCP server checks before re-posting). A crash between commit and dispatch therefore results in retry, never in a lost or duplicated action.

### 6.5 The saga: Durable Functions per story

Each story is one Durable Functions orchestration instance (`instanceId = storyId`), giving us a durable, replayable, inspectable state machine: intake → context assembly → Gate 0 prompt lock → Coder loop → PR raised → **park at Gate 1** (`waitForExternalEvent("Gate1Decision")`) → QE loop → **park at Gate 2** → DevOps pre-prod deploy → UAT → **park at Gate 3** → release step → terminal state. Durable timers run alongside every gate wait: at 24 hours a reminder escalates through Teams to the approver's lead; at 72 hours the run parks as `PARKED_GATE_TIMEOUT` with a Jira comment naming the blocking gate. Gates never auto-approve and never auto-fail — timeout is escalation, not decision. Failures inside a step trigger the compensation path: partial effects are reversed where reversible (close the draft PR, roll back the pre-prod deploy via the DevOps agent's compensating tool), the run is marked `FAILED_<reason>`, and the ticket is updated. Because orchestration state is event-sourced by the Durable runtime, any run can be replayed step-by-step during an audit or incident review.

### 6.6 Webhook failure-mode ledger

| Failure | Detection | Automated response | Human signal |
|---|---|---|---|
| Provider cannot deliver (our ingress down) | Provider retry telemetry + APIM availability alert; nightly reconciliation job diffs Jira/GitHub state against run state | Providers retry with backoff; reconciliation re-drives missed events through the manual-trigger path | P1 page on ingress availability; reconciliation report to platform channel |
| Signature/schema rejection spike | APIM rejection-rate alert | Quarantine sample payloads for forensics | P2 page — probable secret rotation fault or upstream API change |
| Queue backlog / consumer stall | Age-of-oldest-message alert | KEDA scale-out; circuit-open if downstream unhealthy | P2 with backlog dashboard link |
| Poison message | Delivery count exceeds max → DLQ | DLQ depth > 0 is always a P1; payload preserved for replay after fix | P1 page; replay runbook |
| Duplicate/out-of-order events | Dedup hit counters; session ordering | No-op by idempotency design | Weekly hygiene report only |
| Saga stalled mid-step (agent crash) | Watchdog: no heartbeat progress in N minutes | Mark `FAILED_STALE`, compensate, comment on ticket | P1 page with run trace link |

---

## 7. MCP Design — Secure Agent-to-Tool Connectivity

MCP is not a convenience integration layer here; it is the platform's **security and audit boundary**. The rule is absolute: agents possess no SaaS credentials, no SDKs and no raw HTTP egress. The only way an agent can affect the world is by invoking an MCP tool through the gateway. This converts "the agent shouldn't do X" from a prompt aspiration into a physical impossibility.

### 7.1 Topology

A central **MCP Gateway** (the policy enforcement point) fronts four MCP servers over Streamable HTTP inside `snet-mcp`: **Atlassian MCP** (Jira + Confluence tools), **GitHub MCP** (repos, PRs, Actions dispatch — deliberately *no merge tool exists*), **Databricks MCP** (SQL, Jobs, Unity Catalog) and **Synapse MCP**, which remains our custom adapter wrapper exposing pipeline-run and serverless-SQL tools. Servers are stateless Container Apps, version-pinned, contract-tested in CI against recorded fixtures, and canary-deployed. Outbound calls to Atlassian and GitHub egress solely via Azure Firewall's FQDN allow-list.

### 7.2 Identity and authorization

Every agent and every MCP server has its own Entra ID workload identity; the gateway performs OAuth 2.1 token validation and exchanges the agent's identity for a narrowly-scoped credential to the target SaaS (least-privilege app registrations per system — the GitHub app, for instance, has `contents:write` on feature branches and `pull_requests:write`, but not `administration` and not merge rights on protected branches). Authorization is evaluated on **four axes per call**: the caller's tool allow-list, the argument schema (server-side validation, not trust in the model's JSON), per-run quotas (a runaway loop hits a quota wall, not a bill), and **gate state** — the gateway consults the run-state record and refuses gate-fenced tools unless the corresponding human decision is present. `deploy_prod` before Gate 3 approval is rejected with a structured policy error regardless of what any prompt says.

### 7.3 Tool allow-list matrix (normative)

| MCP tool | Coder | QE | DevOps | Constraint |
|---|---|---|---|---|
| `jira.read_issue` / `confluence.read_page` | ✔ | ✔ | ✔ | Read-only |
| `jira.comment`, `jira.transition` | ✔ (to *In Review* only) | ✔ (to *QE Done* request only) | ✔ (deployment statuses only) | Transitions that *are* gates are human-only in Jira workflow config |
| `github.read_repo`, `github.create_branch`, `github.commit`, `github.open_pr`, `github.update_pr` | ✔ | ✖ | ✖ | Feature branches only; protected branches blocked at GitHub and absent from toolset |
| `github.read_pr`, `github.read_checks` | ✔ | ✔ | ✔ | — |
| `github.dispatch_workflow` (test suites) | ✖ | ✔ | ✔ | Named workflows only |
| `databricks.run_job`, `databricks.sql_query` | ✖ | ✔ (test datasets) | ✔ | Unity Catalog permissions bound to agent identity |
| `synapse.run_pipeline`, `synapse.sql_query` | ✖ | ✔ (validation) | ✔ | Custom adapter enforces pipeline allow-list |
| `deploy_nonprod` | ✖ | ✖ | ✔ | Post-Gate-1 only (gateway-checked) |
| `deploy_prod` | ✖ | ✖ | ✔ | **Post-Gate-3 only (gateway-checked)** |
| `github.merge_pr` | — | — | — | **Tool does not exist. Merging is a human act (Gate 1).** |

### 7.4 Audit and prompt-injection defense at the MCP boundary

Every call emits an audit record — caller identity, tool, argument hash, result hash, latency, token cost attribution, `runId`, decision (allow/deny + policy) — to Log Analytics for operations and to **Confidential Ledger** for tamper-evident retention. On the inbound side, MCP is also where the platform's largest prompt-injection surface lives: ticket descriptions, wiki pages and PR comments are authored by parties outside the platform's control. Therefore all tool *results* destined for model context are passed through Content Safety **Prompt Shields** (indirect-injection detection), wrapped in typed delimiters, and stripped of instruction-like patterns before the Context Assembler admits them; a positive shield detection parks the run as `PARKED_RAI_REVIEW` with the offending artifact quarantined for human inspection. The combination — untrusted-content screening on the way in, allow-lists and gate checks on the way out — means a successfully injected instruction still has no tool with which to do harm.

---

## 8. Agent Runtime and the Three-Layer Prompt Architecture

The agents are not hand-built for one ticket. Each model call is assembled at runtime from three governed layers, general at the top, specific at the bottom, and the assembled set is **frozen at Gate 0** before any generation begins.

### 8.1 The prompt stack

| Layer | Content | Owner | Change control | Mutability at runtime |
|---|---|---|---|---|
| **L1 — System Prompt ("constitution")** | Domain-neutral, organization-wide rules: RAI obligations, prohibited actions (never request credentials, never attempt gate bypass, never emit PII — *PII must never appear in any prompt or completion*), security posture, honesty/citation norms, output-contract discipline | AI Governance Board | Full offline eval suite + CAB approval; semver major | Immutable — identical for all agents |
| **L2 — Meta Prompt (role playbook + ticket scaffold)** | Per-agent method: Coder's engineering standards and definition-of-done; QE's test strategy and coverage bars; DevOps' deployment doctrine. Plus the per-ticket scaffolding generated at intake. **Frozen on first run** so the whole run is reasoned under one consistent frame | Platform engineering (playbooks); orchestrator (scaffold) | Eval-gated promotion per agent; semver minor | Frozen at Gate 0 |
| **L3 — User Prompt (task context)** | Live, per-step context assembled by the Context Assembler: the read-back Jira story and acceptance criteria, security-trimmed Confluence spec passages via AI Search RAG, relevant repository slices, prior-step results from Redis working memory | Context Assembler (deterministic code) | Assembly rules are code-reviewed and versioned | Rebuilt each step within a hard token budget with priority-ordered truncation (acceptance criteria are never truncated; boilerplate is first out) |

### 8.2 Gate 0 — Prompt Lock

At run start the orchestrator resolves the pinned L1 and L2 versions from App Configuration, computes SHA-256 hashes of the exact texts, writes those hashes (plus model deployment IDs and MCP server versions) to Confidential Ledger, and stamps the set onto the run record. From that instant the run is *reproducible*: given the run record, auditors can re-derive precisely what instructions governed every generation. Mid-run prompt hotfixes are impossible by construction — a fix means a new prompt version and a fresh run, which is exactly the discipline a regulator expects of a model-driven process.

### 8.3 PromptOps

Prompts live in a Git registry as code: pull-request review, semantic versioning, and a CI pipeline that must pass before promotion — deterministic checks (schema-valid outputs, tool-call syntax, forbidden-content lints) plus an offline evaluation harness over a golden ticket set scored by both rule-based assertions and an LLM-as-judge with human-calibrated rubrics. A prompt version that regresses quality or safety scores cannot reach App Configuration. Every production run logs which versions it used, closing the loop from "which prompt caused this behavior" to "here is the diff and the eval evidence for the fix."

### 8.4 The agents

**Coder** consumes the frozen stack plus repo context, produces branch commits and a PR through GitHub MCP, and must pass the deterministic validator battery (AST parse, linters, secret scan, protected-code/licence check) before its PR is even eligible for Gate 1 — the model proposes, deterministic code disposes. **QE** designs and dispatches test workflows, interrogates results through GitHub/Databricks/Synapse MCP tools (including data-validation queries against test datasets), and produces the evidence package that a human reviews at Gate 2. **DevOps** executes environment promotion through pipeline tools only — pre-prod after Gate 1, production only after Gate 3 unlocks the tool at the gateway — and owns the compensating rollback tools used by the saga's failure path. All three run the observe → reason → act loop with a **hard iteration ceiling per step** (default 5 tool-call cycles); hitting the ceiling parks the run as `PARKED_NEEDS_HUMAN` with a structured "what I tried / where I'm stuck" comment on the ticket, because an agent that cannot converge must ask, not spin.

---

## 9. Memory Governance

The platform's memory doctrine is deliberate minimalism, stated as three rules: **the run is the memory boundary, the systems of record are the long-term memory, and the only learning loop is PromptOps.** There is no autonomous vector-store-of-everything accumulating in a corner of the architecture — that pattern is the memory-governance compliance failure waiting to happen, and it is excluded by design (ADR-11). What memory does exist is governed on four verbs — *admit, scope, attribute, forget* — and every store below has an owner, an admission control, and a deletion story.

### 9.1 Memory stack (normative inventory)

| Store | Role and scope | Written by | Admission control | Decay and deletion |
|---|---|---|---|---|
| L3 context window | Per-call working set; single model call | Context Assembler (deterministic, versioned code) | Priority rules; PII hard-fail; Prompt Shields on retrieved content; entitlement trimming | Rebuilt every step; priority-ordered truncation — acceptance criteria never truncated |
| Redis working memory | Intra-run scratchpad and tool-result transcript; `run:{runId}:*` | Platform layer via Dapr state-store scoping — agents receive run-scoped handles and cannot construct foreign keys | Schema-validated entries only | TTL = run lifetime; purged at terminal state, and on park after snapshot (9.5) |
| Cosmos run record | Durable step ledger, gate decisions, state-of-play snapshots; per `runId` | Orchestrator | Structured events only | Retained per run-retention schedule; continuous backup |
| AI Search spec index | Derived, security-trimmed cache of Confluence | Webhook-driven indexer | Source ACL inheritance; freshness watermark | Deletion tombstones propagate within minutes; weekly full re-crawl backstop |
| Systems of record (Jira, Confluence, GitHub) | Long-term, human-legible memory | Agents via audited MCP write tools, `runId:stepId` footer | Tool allow-lists; gate-aware gateway policy | Native versioning and corporate retention |
| L2 meta playbooks | Distilled behavioral learning | PromptOps pipeline only | Eval-gated semver promotion + review | Superseded versions retained for reproducibility |
| Confidential Ledger + WORM transcripts | Regulatory memory | Platform pipelines | Write-only from the agents' perspective — **no agent read path exists** | 7-year immutability, then defensible deletion |

### 9.2 Context retention

Within a run, durable truth lives in Cosmos and the hot transcript in Redis, and the Context Assembler re-decides admission at every step — retention across steps is a fresh decision under the priority rules, never passive accumulation. Across runs, nothing carries implicitly: the retention signal is *"it was written to a system of record through MCP,"* which converts remembering into an auditable, human-visible act rather than a side effect; the drop signal is the terminal state, which purges the run keyspace. Durable project knowledge (a repository's build quirks, environmental caveats) is written to Confluence, where it is versioned, permissioned, and re-enters future runs through the same governed retrieval path as any other spec content. Behavioral learning is promoted only by distillation into the L2 playbook under eval-gated semver — learning as change control, never as accretion.

### 9.3 Retrieval

Retrieval is two-tier. The baseline bundle is assembled by deterministic code — the read-back ticket, acceptance criteria, spec passages via AI Search, repository slices selected by dependency heuristics. Beyond it, the model may reach outside working context only through allow-listed read tools, audited and quota'd within the per-step iteration ceiling. Rank is not admission: hybrid retrieval (BM25 + vector + reranker) *proposes*, then entitlement trimming, Prompt Shields, and a freshness check against the index watermark *dispose* — a `SpecChanged` event mid-run parks the run as `PARKED_SPEC_DRIFT` rather than serving stale spec. Every admitted chunk is provenance-stamped (source URI, version, content hash) into the trace, so context composition is reconstructable per call. Whether retrieval fetched the *right* thing is measured, not assumed: groundedness checking closes the loop per run, the offline eval harness scores retrieval recall/precision against golden tickets, and Gate 1/2 rejection reasons are correlated with retrieval scores in the Gold layer.

### 9.4 Latency budget

Memory operations sit in the request path and therefore carry a normative budget: **≤ 300 ms p95 aggregate per step** (Redis ~1 ms; Cosmos point reads < 10 ms; AI Search 50–150 ms), with independent fetches fanned out in parallel and enrichment done at index time, never at query time. Breach alerts at P3 (Appendix A). Retrieval is paid once per step, never per loop iteration: within observe → reason → act, tool results append to the Redis transcript and nothing re-retrieves, so a six-iteration step pays one memory tax, not six. Gate 0's frozen L1/L2 eliminates per-call prompt resolution and gives every call in a run an identical prefix — the platform's sanctioned caching lever (provider-side prompt caching). Semantic *response* caching on generation paths is prohibited: reusing a completion for a "similar" prompt is incorrect for context-sensitive code and breaks Gate 0 provenance. Degradation never silently thins context: if Search or Redis is unhealthy, the circuit opens and the run parks as `PARKED_TOOL_DEGRADED` (Section 11), because proceeding with impoverished context is a silent failure by another name.

### 9.5 Pruning and decay

Forgetting is a per-store policy with an owner, not incidental garbage collection. Redis carries TTL equal to run lifetime with explicit purge at terminal state; **on park, working state is first snapshotted into the run record as a structured state-of-play — the same text posted to the Jira ticket — and Redis is purged**, so a parked run is a cold, resumable record rather than a lingering hot brain; resume rebuilds L3 from durable truth. Idempotency records expire just past the dedup window. The index forgets on webhook: Confluence deletions tombstone through the indexer within minutes, with the weekly full re-crawl as backstop, so upstream forgetting propagates to derived stores instead of fossilizing in them. In-context, priority-ordered truncation is decay in miniature; WORM is the deliberate *anti*-decay tier — seven years of regulatory remembering followed by defensible deletion. Capacity-and-age dashboards per store make "grows forever" a visible defect rather than a discovery.

### 9.6 Privacy and data boundaries

The tenancy unit is the run and, behind it, the story, the squad and the humans involved. Isolation is structural rather than filtered: Redis access flows through Dapr state-store scoping, so an agent holds a run-scoped handle and cannot construct another run's keys; retrieval is security-trimmed to the agent identity's entitlements, so an agent cannot fetch — and therefore cannot leak — beyond its clearance; runs share no mutable store other than the systems of record, which enforce their own ACLs. Session-to-long-term bleed is prevented by *removing the write path, not filtering it*: there is no autonomous long-term store to bleed into, and PII hard-fails at assembly so it cannot transit even within a run. The exhaust is one-way — no MCP tool exposes the WORM transcripts or the Ledger, and Unity Catalog grants exclude the platform-telemetry schemas from agent identities — so past sessions cannot seep back in as ungoverned memory. Quarterly chaos drills include contamination tests: attempted cross-run Redis reads and over-entitled retrievals must fail closed and page.

### 9.7 Session boundaries

Normatively, **session = run**, and the boundary is architectural. A session begins at Gate 0 — the prompt lock *is* the session's identity: `runId` plus frozen prompt hashes plus pinned model and tool versions — and ends only at an explicit terminal state. Park and pause suspend the same session (same `runId`, same frozen set); a gate rejection remains in-session via the remediation sub-orchestration, with reviewer comments injected into L3. A re-drive or a fresh attempt at the same story is a *discrete new session*: new `runId`, new Gate 0 lock, possibly newer prompt versions, with continuity flowing only through the ticket, the PR and the wiki. The discreteness is the point: an agent that remembers something a reviewer cannot see is an audit gap, so cross-run continuity is externalized into human-legible, access-controlled artifacts (ADR-12).

---

## 10. Human Gates

| Gate | Decision | System of record | Enforcement (two independent layers) | Timeout behavior |
|---|---|---|---|---|
| **Gate 0** | Prompt set frozen for the run | Confidential Ledger | Orchestrator will not dispatch step 1 without a lock record | n/a — automatic, but its *absence* blocks everything |
| **Gate 1** | PR review and merge | GitHub | Branch protection + CODEOWNERS (agent identities cannot merge) **and** no merge tool exists in MCP | 24 h escalate → 72 h park `PARKED_GATE_TIMEOUT` |
| **Gate 2** | QE sign-off | Jira transition | Transition permissioned to QE leads in Jira workflow **and** saga only resumes on verified webhook from a permissioned actor (read-back confirms actor and transition) | as above |
| **Gate 3** | UAT / release approval | Jira transition | Permissioned transition **and** `deploy_prod` tool remains locked at the MCP gateway until the decision is present in run state | as above |

Approvals are *surfaced* in Microsoft Teams as adaptive cards carrying the evidence package (diff summary, QE results, cost-to-date, RAI events) with deep links — but the click that counts happens in GitHub or Jira, preserving a single source of decision truth. Every decision is read back (actor, timestamp, verdict), written to the run record and to Confidential Ledger. A rejection is a first-class outcome: the saga routes to a remediation sub-orchestration with the reviewer's comments injected into L3 context, bounded by a remediation-cycle ceiling before the run parks for human triage.

---

## 11. Zero-Silent-Failure Engineering

The guarantee is stated operationally: **every run reaches an explicit terminal or parked state, every such state is visible on the Jira ticket within 60 seconds, and every abnormal path pages a human.** The mechanisms, several introduced above, compose as follows.

**Structural mechanisms.** DLQs on every queue with depth-greater-than-zero as an unconditional P1; the transactional outbox so effects are never half-applied; idempotency stores so retries are safe; saga compensation so partial work is unwound, not abandoned; the watchdog that converts "no heartbeat" into `FAILED_STALE` plus a page; durable gate timers so waiting is bounded and escalated; the per-step iteration ceiling so reasoning loops cannot spin invisibly; the per-run budget that parks rather than truncates; nightly reconciliation that diffs SaaS reality against run state and re-drives any divergence.

**Cultural/engineering mechanisms.** A "no swallow" code policy — empty catch blocks and log-and-continue paths fail code review; all errors are structured (`errorClass`, `runId`, `stepId`, remediation hint) so alerts are actionable; the alert catalog (Appendix A) is maintained as code alongside the platform, and any new failure mode discovered in an incident must land with its alert in the same fix PR. Quarterly **chaos drills** exercise the guarantee: kill an agent replica mid-step, drop a webhook secret, poison a queue message, expire a SaaS credential — each drill must demonstrate detection, safe parking, human notification and clean resume.

**Failure-mode matrix (platform level).**

| Failure | Detection | Automated response | Terminal/parked state | Human signal |
|---|---|---|---|---|
| LLM timeout / 5xx / spillover exhausted | APIM backend health + retry budget exceeded | Retry with backoff across pool; then park | `PARKED_MODEL_UNAVAILABLE` | P1 if platform-wide; P3 per-run |
| RAI block (input or output) | Content Safety verdict | Quarantine artifact; park | `PARKED_RAI_REVIEW` | P2 to RAI review queue |
| Deterministic validation failure (AST/lint/secrets) | Validator pipeline | Bounded self-remediation cycles, then park | `PARKED_NEEDS_HUMAN` | Ticket comment + squad channel |
| Tool 4xx/5xx via MCP | Gateway structured error | Circuit breaker per server; retry idempotently; park on exhaustion | `PARKED_TOOL_DEGRADED` | P2 with server health link |
| Budget cap reached | FinOps meter vs run cap | Pause exactly at checkpoint | `PAUSED_BUDGET` | Approver card in Teams: extend or abandon |
| Gate timeout | Durable timer | Escalation ladder | `PARKED_GATE_TIMEOUT` | Teams escalation to approver's lead |
| Spec changed mid-run | Confluence webhook `SpecChanged` | Park; never silently absorb drift | `PARKED_SPEC_DRIFT` | Ticket comment tagging BA + reviewer |
| Prompt/config resolution failure at Gate 0 | Lock step exception | Run refuses to start | `FAILED_PROMPT_LOCK` | P2 to platform team |

---

## 12. Responsible AI and Regulatory Compliance

The RAI posture is layered so that no single control is load-bearing.

**Model-boundary controls.** Every LLM call passes the RAI Guard twice: pre-model — Prompt Shields (jailbreak and indirect-injection detection over both user context and tool-retrieved content), PII scrub (Presidio-class detection with hard-fail semantics: PII in a candidate prompt aborts assembly, because *PII must never appear*, not "should be minimized"), and policy lints; post-model — harm-category screening, groundedness checking for generated documentation against retrieved spec passages, and **protected-material detection for code** to manage licence-contamination risk in the Coder's output. Generated code additionally faces the deterministic battery (AST validity, linters, dependency and secret scanning) — a class of validation LLMs cannot be trusted to self-report.

**Structural controls.** The three human gates are the platform's human-oversight mechanism in the sense required by EU AI Act Article 14-style obligations and mapped to NIST AI RMF (Govern: board-owned constitution and this document; Map: the run/step ledger; Measure: the eval harness and Gold-layer quality KPIs; Manage: gates, parking states, kill switch). For financial-services model-risk expectations (SR 11-7 / APRA CPS 230-style operational-risk lenses), the platform maintains a model inventory (deployments, versions, intended use), independent validation via the offline eval harness with challenger prompts, and ongoing monitoring through drift dashboards; the Confidential Ledger plus WORM transcripts constitute the effective-challenge evidence base.

**Kill switch.** A single App Configuration feature flag halts intake platform-wide; in-flight runs park at their next checkpoint (never mid-write, thanks to the outbox). Flag flips are PIM-gated, ledgered, and drilled quarterly.

**Data residency and classification.** All processing is pinned to the chosen Azure geography; Purview classifies the lakehouse and produces a standing **no-PII attestation** over Bronze/Silver/Gold platform telemetry. Confluence/Jira content entering prompts is security-trimmed to the agent identity's entitlements — the agent can never read (hence never leak) beyond its clearance.

## 13. Cost Predictability

Token spend is treated like any other metered production resource: budgeted, rate-limited, attributed and forecast. **Capacity:** a PTU baseline is sized from PoC telemetry (p95 concurrent runs × tokens per step) and fronted by APIM's backend pool; overflow spills to PAYG deployments so bursts degrade cost-efficiency, never availability — and the spillover ratio is itself an alerting metric that drives PTU right-sizing reviews. **Rate control:** `llm-token-limit` policies cap tokens-per-minute per agent identity, so one misbehaving loop cannot starve the fleet. **Run control:** each run carries a hard token/currency cap; breaching it triggers `PAUSED_BUDGET` and a human extend/abandon decision — this is simultaneously the primary cost control and a silent-failure guard against degenerate loops. **Model economics:** the LLM Marketplace routes by task class — routing/summarization on the small tier, code generation on the code tier, verification on the validation tier — and prompt-caches the stable L1/L2 layers, which Gate 0's freezing makes maximally cache-friendly. **Attribution:** `emit-token-metric` dimensions (agent, runId, storyId, squad) flow to the Gold layer, yielding **cost per story** and per-squad chargeback on the same Power BI surface as delivery KPIs; Cost Management budgets with anomaly detection page FinOps before finance month-end ever can.

## 14. Auditability and Data Governance

One correlation spine — W3C `traceparent` plus `runId` — is stamped at APIM and propagated through queue message properties, saga state, agent spans, MCP audit records and even outbound artifacts (every agent-authored Jira comment and PR description carries a discreet `runId:stepId` footer). Consequently a regulator's question — *"show me everything about this change"* — is answered by one query. Three evidence stores serve different burdens of proof: **Confidential Ledger** (tamper-evident, receipt-verifiable) records the compact chain of accountable facts — run start, Gate 0 prompt hashes and model/tool versions, every gate decision with actor, every external write, terminal state; **WORM-immutable Blob** retains full prompt/completion transcripts and evidence packages for seven years under legal-hold capability with access itself audited; **the medallion Gold layer** provides the queryable analytical view. Purview supplies lineage from webhook envelope to KPI, so even the analytics on the platform are themselves auditable.

## 15. Security Architecture (summary of controls)

Identity: workload identities everywhere, zero shared secrets, PIM for all human privileged roles, CI/CD via OIDC federation with no long-lived deploy credentials. Network: private endpoints for all PaaS, internal-only Container Apps environment, firewall-controlled egress restricted to the two SaaS FQDN sets, default-deny NSGs. Secrets: HSM-backed Key Vault with automated rotation of webhook and SaaS credentials. Supply chain: signed images in ACR, scan-on-push, signature verification at deploy, SBOM retention. Threat-model highlights specific to agentic systems — prompt injection (Section 7.4), confused-deputy via tool arguments (server-side schema validation and entitlement re-checks), gate bypass (dual enforcement, no merge tool), data exfiltration (egress allow-list means a compromised agent has nowhere to send anything). Defender for Cloud provides posture management across the landing zone; findings feed the same alerting spine as runtime failures.

## 16. Medallion Data Plane Integration

The existing Databricks/Synapse lakehouse gains a new, well-behaved tenant: the platform's own telemetry.

| Layer | Contents | Producer | Primary consumers |
|---|---|---|---|
| **Bronze** | Raw webhook envelopes, MCP audit stream, run/step/token events (via Event Hubs capture) | Platform | Forensics, replay, reconciliation |
| **Silver** | Conformed Delta tables: `runs`, `steps`, `tool_calls`, `gate_decisions`, `token_usage`, `rai_events` | Databricks jobs (Unity Catalog) | Eval-set curation, engineering analytics |
| **Gold** | DORA metrics, gate cycle-time, cost per story/point, agent quality KPIs (PR rework rate, eval scores, RAI incident rates) | Databricks jobs | Synapse serverless SQL → Power BI executive and audit dashboards |

The agents also *consume* this plane: QE runs validation queries against governed test datasets through the Databricks/Synapse MCP servers, and the eval harness draws its golden sets from Silver — the platform literally learns from its own governed exhaust.

## 17. Observability and SLOs

OpenTelemetry semantic conventions for GenAI spans are adopted so a single trace renders webhook → queue → saga step → prompt assembly → model call (with token counts) → tool calls → SaaS write. Grafana boards cover run health, gate latency, DLQ status, model latency/spillover, token burn and RAI events; alert rules are code-reviewed IaC.

| SLO | Target |
|---|---|
| Webhook receipt → run start (p95) | < 60 s |
| Gate decision → saga resume (p95) | < 30 s |
| Run heartbeat gap (max, before watchdog) | 5 min |
| DLQ depth (steady state) | 0 |
| Terminal/parked state mirrored to Jira | < 60 s |
| Platform availability (ingress + orchestration) | 99.9 % |
| Full-trace coverage of runs | 100 % |
| Per-step memory operations, aggregate (p95) | < 300 ms |

## 18. Environments, CI/CD and PromptOps

Three isolated subscriptions (dev/test/prod) built from the same Bicep/Terraform definitions; **non-prod agents bind exclusively to sandbox Jira/Confluence and a segregated GitHub org** — agent code in test can never touch production tickets or repos, enforced by both configuration and distinct app registrations. Promotion of agent images, MCP servers and prompts flows through GitHub Actions (OIDC-federated) with the eval harness as a mandatory quality gate for anything that shapes model behavior; infrastructure changes ride the corporate CAB. Canary strategy: new prompt or agent versions first take a configurable slice of low-risk stories (label-selected) with automatic rollback on KPI regression.

## 19. Disaster Recovery and Business Continuity

Control-plane RTO 4 h, RPO 15 min. Cosmos continuous backup with zone redundancy; Service Bus Premium geo-DR alias; APIM zone-redundant with config in IaC for regional rebuild; Container Apps redeploy from ACR in the paired region (Australia Southeast), with the caveat that Azure OpenAI capacity is re-established per regional model availability — the DR runbook includes a reduced-capacity mode (intake throttled, PTU re-provisioned or PAYG-only). Because the SaaS systems of record are external and every effect is idempotent, the blast radius of a regional loss is limited to in-flight runs, which resume or re-drive cleanly from durable state; a quarterly game-day proves it.

## 20. Key Architecture Decisions

| # | Decision | Alternatives considered | Rationale |
|---|---|---|---|
| ADR-01 | Durable Functions for orchestration | Logic Apps; custom orchestrator on ACA | Code-first sagas, native human-interaction pattern (`waitForExternalEvent` + timers), event-sourced replayability for audit |
| ADR-02 | Container Apps for agents and MCP | AKS | KEDA/Dapr built-in, lower operational surface; AKS remains the documented exit path at scale |
| ADR-03 | Service Bus (not Event Grid alone) as backbone | Event Grid push; Storage queues | Sessions for per-story ordering, DLQs, duplicate detection — all load-bearing for the guarantees |
| ADR-04 | Central MCP gateway (not direct agent→server) | Per-agent direct MCP connections | Single policy-enforcement and audit point; gate-aware authorization must not be replicated N times |
| ADR-05 | Webhooks as hints + read-back | Trust payloads | Closes forgery/staleness/truncation classes; negligible latency cost |
| ADR-06 | Gate 0 prompt freeze per run | Live prompt resolution per call | Reproducibility and regulator-defensible provenance outweigh hotfix convenience |
| ADR-07 | PTU baseline + PAYG spillover behind APIM | Pure PAYG; pure PTU | Predictable cost floor with burst headroom; spillover ratio drives capacity reviews |
| ADR-08 | No merge tool, ever | Gated merge tool | Removing the capability is stronger than guarding it; Gate 1 stays unconditionally human |
| ADR-09 | Synapse MCP as custom adapter | Wait for first-party server | Preserves PoC investment; contract-tested wrapper isolates future replacement |
| ADR-10 | Confidential Ledger + WORM dual evidence | Log Analytics alone | Tamper-evidence and 7-year immutability are compliance requirements, not observability features |
| ADR-11 | No autonomous long-term agent memory; learning promotes only through PromptOps | Vector/episodic long-term memory store | Ungoverned accretion is the memory compliance-failure mode; distillation into eval-gated L2 keeps learning under change control with rollback |
| ADR-12 | Session = run; cross-run continuity lives in the systems of record | Persistent cross-run agent memory | Preserves Gate 0 reproducibility; continuity stays human-legible and access-controlled; discrete sessions bound blast radius |

## 21. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Prompt injection via ticket/wiki/PR content | Agent manipulation | Prompt Shields on all tool outputs; typed delimiters; allow-lists mean injected intent has no dangerous tool; `PARKED_RAI_REVIEW` quarantine |
| SaaS API/webhook contract drift | Broken ingress or tools | Schema validation alerts at edge; contract tests on MCP servers; version pinning; rejection-spike paging |
| Model behavior drift across versions | Quality/safety regression | Pinned deployments; eval harness gating every change; canary slice with auto-rollback |
| Approver fatigue → rubber-stamping | Gate erosion | Evidence-package cards designed for 2-minute review; gate-latency and rework KPIs surfaced to leadership; rotation of reviewers |
| Webhook storm (bulk Jira edits) | Backlog/latency | APIM throttling, KEDA scale-out, session isolation per story, backlog SLO alerting |
| Cost overrun via degenerate loops | Budget breach | Iteration ceilings, per-run caps with `PAUSED_BUDGET`, per-identity token limits, anomaly alerts |
| Single-region model capacity event | Throughput loss | Spillover pool, DR reduced-capacity mode, multi-deployment routing |
| Over-trust in agent output at Gate 1 | Defect leakage | Deterministic validator battery precedes human review; QE agent evidence package; rework-rate KPI feedback loop |
| Cross-boundary memory bleed (run-to-run, or retrieval beyond entitlement) | Compliance breach / data leak | Dapr-scoped Redis handles; security-trimmed retrieval; no autonomous long-term store; no agent read path to Ledger/WORM or telemetry schemas; chaos-drill contamination tests |

---

## Appendix A — Alert Catalog (extract, maintained as code)

P1: ingress availability; any DLQ depth > 0; watchdog `FAILED_STALE`; Confidential Ledger write failure; kill-switch activation. P2: webhook rejection-rate spike; MCP server circuit open; RAI parked-run queue growth; budget anomaly; spillover ratio > threshold. P3: per-run model retries exhausted; gate reminder escalations; eval-score dip on canary slice; per-step memory-budget breach; index-tombstone propagation lag.

## Appendix B — Run States (normative)

`RUNNING`, `AWAITING_GATE_{1|2|3}`, `PAUSED_BUDGET`, `PARKED_NEEDS_HUMAN`, `PARKED_RAI_REVIEW`, `PARKED_SPEC_DRIFT`, `PARKED_GATE_TIMEOUT`, `PARKED_TOOL_DEGRADED`, `PARKED_MODEL_UNAVAILABLE`, `COMPLETED`, `FAILED_STALE`, `FAILED_PROMPT_LOCK`, `FAILED_<reason>`, `ABANDONED_BY_HUMAN`. Every state transition writes to Cosmos, emits an event to Bronze, and (for human-meaningful states) comments on the Jira ticket.

## Appendix C — Diagram Sources

The two diagrams accompany this document as separately rendered artifacts and are the normative visual reference: `01_Agentic_SDLC_HighLevel_Architecture.mermaid` (capability view, Section 4) and `02_Agentic_SDLC_Detailed_Azure_Architecture.mermaid` (landing-zone engineering view, Section 5). Their Mermaid sources are version-controlled with this document.
