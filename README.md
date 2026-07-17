# Agentic SDLC — day-one starter

This repository is a personal-scale, deployment-ready scaffold for a three-agent software-delivery saga. Coder, QE, and DevOps agents move one Jira story through three human gates while Azure Durable Functions preserves the workflow. Webhooks are hints, every consequential action is read back, and no agent has a merge tool.

It is a starter, not a production control plane. External read-back, Jira comment delivery, real workflow dispatch, MCP authentication, and production deployment are explicit phase-4 seams. `AGENT_MODE=stub` and `deployFoundry=false` are the defaults.

## Architecture at a glance

```text
GitHub / Jira / Confluence webhooks
              |
      Functions HTTP + HMAC
              |
   Durable story_saga (instance/story)
              |
 Gate 0 -> Coder -> G1 -> QE -> G2 -> DevOps -> G3 -> Release
              |
      Cosmos run ledger + Blob Bronze JSONL + Jira mirror
              |
 Foundry prompt agents -> per-role GitHub/Atlassian MCP allow-lists
```

The complete production reference and diagrams are in [`docs/`](docs/). Personal substitutions are recorded in [`docs/DEVIATIONS.md`](docs/DEVIATIONS.md).

## What is scaffolded

- Subscription-scope Bicep for a resource group, capped Log Analytics, workspace-based Application Insights, Storage/Bronze, Cosmos DB, Linux Consumption Functions, managed-identity RBAC, and optional Foundry resources.
- A Python v2 Durable Functions app with authenticated GitHub/Atlassian receivers, idempotency, deterministic orchestration, Gate 0 hashing, three durable human waits, 24/72-hour timers, bounded remediation, compensation intents, and a stale-run watchdog.
- Versioned L1/L2 prompts and Coder/QE/DevOps Foundry definitions with hard MCP allow-lists. `merge` is rejected by validation and absent from every definition.
- Offline unit tests for the security and deterministic-policy seams.

## Prerequisites

- Python 3.11 (the deployed Functions runtime) and `venv`
- Azure CLI with Bicep support
- Azure Functions Core Tools 4 for local hosting or publishing
- An Azure subscription; optional Foundry deployment requires model availability/quota in `foundryLocation`

Do not put credentials in this repository. Local secrets belong only in the ignored `src/functions/local.settings.json`; deployed webhook secrets must be added as Function App settings after provisioning. MCP provider authentication is a phase-4 connection step.

## Verify locally

From the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r src/functions/requirements.txt -r src/agents/requirements.txt pytest
pytest -q
python -m compileall src
python -c "import sys; sys.path.insert(0, 'src/functions'); import function_app"
python src/agents/create_agents.py --dry-run
az bicep build --file infra/main.bicep
```

The agent dry run makes no Azure or MCP calls. `--verify-tools` performs live MCP `initialize` and `tools/list`; unreachable servers warn, while reachable servers with unknown allow-list entries fail validation. Atlassian tool names are intentionally marked `[VERIFY]` until checked against the target tenant.

## Provision and publish

Always inspect the change first:

```powershell
.\scripts\deploy.ps1 -WhatIf
.\scripts\deploy.ps1
```

Foundry and model deployments are opt-in and token-billed:

```powershell
.\scripts\deploy.ps1 -DeployFoundry -FoundryLocation eastus2 -WhatIf
.\scripts\deploy.ps1 -DeployFoundry -FoundryLocation eastus2
```

The deployment script prints the exact resource names and next commands. Set both webhook secrets, copy the canonical prompts into the Functions publish folder, and publish:

```powershell
az functionapp config appsettings set --resource-group <rg> --name <function-app> --settings GITHUB_WEBHOOK_SECRET='<secret>' JIRA_WEBHOOK_SECRET='<secret>'
Copy-Item -Recurse prompts src/functions/prompts
Push-Location src/functions
func azure functionapp publish <function-app> --python
Pop-Location
```

If Foundry was deployed, create the agents only after provider connections and exact remote tool names are verified:

```powershell
python src/agents/create_agents.py --dry-run
python src/agents/create_agents.py --endpoint '<project-endpoint>' --verify-tools
```

## Saga contract

The receiver creates `runId` and starts one Durable instance per story. The orchestrator uses only durable time/tasks and activities:

1. Freeze exact L1/L2 bytes and model deployment names at Gate 0.
2. Read back the story, run Coder, and await `Gate1Decision` in GitHub.
3. Run QE and await `Gate2Decision` in Jira.
4. Run DevOps pre-production and await `Gate3Decision` in Jira.
5. Run the post-Gate-3 release step and complete.

Every transition writes the Cosmos ledger, appends a Bronze event, and formats a Jira mirror comment. Gates escalate after 24 hours and park after 72 hours, but they never auto-decide; the original event wait remains resumable. Rejections enter a three-cycle remediation loop. Agent effort is capped at five cycles and the run token cap parks as `PAUSED_BUDGET`.

## Cost posture

The template uses Consumption/Standard/free-tier-eligible shapes and excludes APIM, Service Bus, Redis, Container Apps, VNets, Confidential Ledger, Databricks, Synapse, AI Search, and PTU. This is not a promise of zero spend: Log Analytics ingestion beyond grants, Storage, Cosmos beyond the free grant, outbound traffic, and optional model tokens can incur charges. Run `-WhatIf`, review regional pricing, set subscription budgets, and keep `deployFoundry=false` until needed.

## Delivery phases

- Day one (this repo): infrastructure definitions, orchestration contract, stub activities, prompt/agent policy, offline tests.
- Phase 4: provider OAuth/project connections, exact MCP tool verification, real read-back/Jira mirror/workflow adapters, model invocation evaluation.
- Phase 5: deployment pipeline, end-to-end signed webhook tests, alerts/dashboards, budget automation, failure drills.
- Phase 6: production controls from the ADD—gateway policy, broker/DLQ, private networking, RAI guard, immutable audit, data governance.

## Risk register

| Risk | Level | Day-one treatment |
|---|---:|---|
| `azure-ai-projects` preview API drift | High | All SDK contact is isolated in `src/agents/foundry_api.py`; dry-run validation has no Azure imports. |
| Atlassian MCP tool-name drift | High | Proposed entries are marked `[VERIFY]`; live `tools/list` fails on unknown names when reachable. |
| GPT-5 deployment/version availability by region | Medium | Foundry is flag-gated and separately located; model deployment failures do not block the core platform. |
| Durable Python replay mistakes | Medium | IDs are minted at ingress, time comes from durable context, I/O stays in activities, and losing timers are cancelled. |
| Cosmos free tier already used | Low | `cosmosFreeTier` is a parameter; set it false if the subscription already has one. |
| MCP authentication not wired to Foundry | Medium | The attachment seam is documented; agents should not be created live until project connections are configured. |

## Repository map

- `infra/` — subscription Bicep, resource modules, parameters
- `scripts/deploy.ps1` — what-if/deploy wrapper and safe post-deploy guidance
- `src/functions/` — webhook, saga, activities, adapters, watchdog
- `src/agents/` — definitions, validator, live MCP verification, SDK seam
- `prompts/` — canonical Gate 0 prompt bytes
- `tests/` — offline policy/security tests
- `docs/` — production ADD, architecture diagrams, deviations
