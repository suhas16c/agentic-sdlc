# Personal-scale deviations from the production ADD

The production architecture remains the design reference. This starter intentionally substitutes consumption-oriented services so it can be explored in a personal Azure subscription. A substitution is not a claim of production equivalence.

| Production component | Day-one substitute | Consequence / exit path |
|---|---|---|
| API Management webhook gateway | Anonymous Functions HTTP routes with provider HMAC/shared-secret verification | No APIM policy layer or throttling. Add APIM only for a funded production environment. |
| Service Bus session queues | Direct Durable client start/event raise plus Cosmos idempotency | Durable instance-per-story serialization is retained, but there is no broker backlog or DLQ. |
| Container Apps agent runtime | Foundry prompt-agent definitions, optional and flag-gated | Agent creation and invocation remain preview-SDK seams. `AGENT_MODE=stub` is the safe default. |
| Central MCP gateway | Per-agent Foundry MCP `allowed_tools` plus saga gate fencing | No central argument-policy/audit proxy on day one. Provider-side permissions remain required. |
| Redis working memory | Durable history and Cosmos run/step documents | No low-latency scratchpad. Add only when measured load requires it. |
| Confidential Ledger + WORM Blob | Cosmos `stateHistory` plus append-only Bronze JSONL | Useful evidence, but not tamper-evident or compliance-retention grade. |
| Elastic Premium Functions | Linux Consumption Y1 | Scale-to-zero and low fixed cost; cold starts and execution constraints apply. |
| Multi-region Cosmos | Single-region shared-throughput Cosmos with optional free tier | No regional failover. Only one free-tier account is permitted per subscription. |
| PTU model pool behind APIM | Optional low-capacity GlobalStandard deployments | Pure token billing; Foundry is off by default. |
| RAI Guard and quarantine pipeline | Reserved `PARKED_RAI_REVIEW` state and prompt rules | Automated Prompt Shields, PII scrub, and quarantine are deferred. Do not use real PII. |
| AI Search, Databricks, Synapse, Purview, Power BI | Omitted | Day one produces raw Bronze events only. |
| Private networking / Firewall / private endpoints | Public service endpoints with authentication and least-privilege managed identity | Suitable only for personal development. A production build must restore network isolation. |

Platform Jira mirroring is deliberately a REST-shaped stub because it is orchestration plumbing, not an agent capability. The three agents themselves have no SaaS SDK or raw HTTP path: their intended external actions remain MCP-only.
