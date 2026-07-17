# CLAUDE.md — Agentic SDLC Personal Build (Azure AI Foundry)

## Mission
Personal-scale replica of an enterprise Agentic SDLC platform: three AI agents (Coder, QE, DevOps) execute a story's delivery lifecycle across Jira, Confluence and GitHub, driven purely by webhooks, connected to tools only through MCP, governed by three human gates plus a Gate 0 prompt lock. Runs on a personal Azure subscription — consumption billing only, ~$0 fixed cost.

## Context documents (read the relevant section before major decisions)
- `docs/Agentic_SDLC_Production_Architecture_Design_Document.md` — the reference production ADD. This repo implements its concepts at personal scale; when in doubt, mirror its semantics, not its SKUs.
- `docs/01_Agentic_SDLC_HighLevel_Architecture.mermaid` — capability view.
- `docs/02_Agentic_SDLC_Detailed_Azure_Architecture.mermaid` — production landing-zone view (reference only; we deliberately do NOT build the network layer).

## Architecture invariants — never violate
1. Webhooks are the only trigger. Payloads are hints: read back the entity via MCP before acting (ADD §6.3).
2. Agents reach tools only through MCP with per-agent `allowed_tools` lists. No SaaS SDKs in agent code. No merge tool exists for anyone (ADD §7.3).
3. Three human gates: G1 = PR review/merge (GitHub branch protection), G2 = QE sign-off (Jira transition), G3 = UAT/release (Jira transition). Gates never auto-approve and never auto-fail; timeout = escalate then park. `deploy_prod` unlocks only after G3.
4. Gate 0: at run start, SHA-256 hash the exact L1+L2 prompt set and model deployment names into the run record. Prompts are frozen for the run.
5. Zero silent failures: every run ends in an explicit terminal or parked state from the ADD Appendix B enum, mirrored as a Jira comment within a minute. No swallowed exceptions — structured errors `{errorClass, runId, stepId, hint}`.
6. Iteration ceiling: 5 tool-call cycles per step → `PARKED_NEEDS_HUMAN` with a "what I tried / where I'm stuck" ticket comment. Per-run token cap → `PAUSED_BUDGET`.
7. Run = session. No cross-run agent memory, no Foundry Memory feature; continuity lives only in Jira/GitHub/Confluence (ADD §9, ADR-11/12).

## Cost constraints — hard rules for a personal subscription
- Free/consumption tiers only: Functions Consumption plan, Cosmos DB free tier (1000 RU/s + 25 GB), AI Search F0 (optional), App Insights within the 5 GB/month grant, Blob storage.
- Models: `gpt-5-mini` is the default for everything; `gpt-5` only for steps explicitly flagged `tier: reason`. Set low TPM limits on every deployment.
- NEVER introduce: PTU/provisioned throughput, Foundry hosted agents (container-hour billing), Foundry Memory, Bing grounding, Redis, APIM, VNets/private endpoints/Firewall, Databricks, Synapse, Confidential Ledger. If a task seems to need one, stop and ask.

## Stack
- Azure AI Foundry project; prompt agents created via the Azure AI Projects SDK (Python).
- MCP tools on agents: GitHub remote MCP (`https://api.githubcopilot.com/mcp/`), Atlassian Rovo MCP (`https://mcp.atlassian.com/v1/mcp`), each with explicit `allowed_tools`.
- Azure Durable Functions (Python v2 programming model) for the per-story saga: webhook receiver with HMAC verification → orchestrator with `wait_for_external_event` per gate → activities that invoke Foundry agents.
- Cosmos DB (free tier): run state, step ledger, idempotency store. Blob: Bronze JSONL run/step/tool events.
- IaC: Bicep, deployed with `azd` or `az deployment`.

## Target repo layout
```
infra/            # Bicep: rg, storage, functions, cosmos (free tier), app insights, log analytics
src/functions/    # webhook_receiver, orchestrator, activities/, watchdog
src/agents/       # agent factory scripts + MCP allow-list config
prompts/          # L1_system.md, L2_coder.md, L2_qe.md, L2_devops.md (semver in git)
docs/             # ADD + diagrams (context, read-only)
tests/            # unit tests for HMAC, idempotency, state machine, Gate 0 hashing
```

## Build phases (work one phase per session; each ends deployed + smoke-tested)
1. `infra/` Bicep + deploy: resource group, storage, Functions app, Cosmos free tier, App Insights.
2. Foundry: model deployments (gpt-5-mini, gpt-5) + the three prompt agents with MCP allow-lists, created idempotently by script.
3. Saga skeleton: webhook receiver (GitHub HMAC-SHA256 + Jira secret check), orchestrator with run states, Cosmos persistence, gate wait/resume by external event.
4. Wire real webhooks (GitHub repo + Jira Automation) and gates (branch protection, permissioned transitions); end-to-end on a toy story.
5. Guardrails: Gate 0 hashing, iteration ceiling, token cap → `PAUSED_BUDGET`, kill-switch app setting, Bronze JSONL logging, watchdog timer function.
6. Demo: one full story Coder → G1 → QE → G2 → DevOps → G3 with evidence trail on the ticket.

## Working agreements
- Prefer the smallest deployable increment; commit after each completed subtask.
- Never commit secrets; use `local.settings.json` (gitignored) and app settings.
- Every agent-authored comment/PR body carries a `runId:stepId` footer.
- Before adding any Azure resource, check the cost-constraints list above; when uncertain, ask the human — that is the platform's own philosophy.
