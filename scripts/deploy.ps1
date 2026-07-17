[CmdletBinding()]
param(
    [string]$Location = "australiaeast",
    [string]$EnvName = "asdlc",
    [switch]$DeployFoundry,
    [string]$FoundryLocation = "eastus2",
    [switch]$WhatIf
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$templateFile = Join-Path $repoRoot "infra\main.bicep"
$parameterFile = Join-Path $repoRoot "infra\main.bicepparam"
$deploymentName = "asdlc-{0}-{1}" -f $EnvName, (Get-Date -Format "yyyyMMddHHmmss")
$deployFoundryValue = $DeployFoundry.IsPresent.ToString().ToLowerInvariant()

Write-Host "Checking Azure CLI session..."
az account show --output none
if ($LASTEXITCODE -ne 0) {
    throw "Azure CLI is not signed in. Run 'az login' and select the intended subscription."
}

$commonArguments = @(
    "--name", $deploymentName,
    "--location", $Location,
    "--template-file", $templateFile,
    "--parameters", $parameterFile,
    "--parameters", "envName=$EnvName", "location=$Location", "deployFoundry=$deployFoundryValue", "foundryLocation=$FoundryLocation"
)

if ($WhatIf) {
    Write-Host "Running subscription deployment what-if..."
    az deployment sub what-if @commonArguments
    if ($LASTEXITCODE -ne 0) { throw "Azure what-if failed." }
    exit 0
}

Write-Host "Creating subscription deployment..."
$resultJson = az deployment sub create @commonArguments --output json
if ($LASTEXITCODE -ne 0) { throw "Azure deployment failed." }
$result = $resultJson | ConvertFrom-Json
$outputs = $result.properties.outputs

Write-Host ""
Write-Host "Deployment complete"
Write-Host ("Resource group : {0}" -f $outputs.resourceGroupName.value)
Write-Host ("Function app  : {0}" -f $outputs.functionAppName.value)
Write-Host ("Storage       : {0}" -f $outputs.storageAccountName.value)
Write-Host ("Cosmos DB     : {0}" -f $outputs.cosmosAccountName.value)
if ($outputs.foundryProjectEndpoint.value) {
    Write-Host ("Foundry       : {0}" -f $outputs.foundryProjectEndpoint.value)
}

Write-Host ""
Write-Host "Next steps (secrets are deliberately absent from IaC):"
Write-Host ("az functionapp config appsettings set --resource-group {0} --name {1} --settings GITHUB_WEBHOOK_SECRET='<secret>' JIRA_WEBHOOK_SECRET='<secret>'" -f $outputs.resourceGroupName.value, $outputs.functionAppName.value)
Write-Host ("Copy-Item -Recurse -Force '{0}' '{1}'" -f (Join-Path $repoRoot "prompts"), (Join-Path $repoRoot "src\functions\prompts"))
Write-Host ("Push-Location '{0}'; func azure functionapp publish {1} --python; Pop-Location" -f (Join-Path $repoRoot "src\functions"), $outputs.functionAppName.value)
if ($DeployFoundry) {
    Write-Host ("python src/agents/create_agents.py --endpoint '{0}' --verify-tools" -f $outputs.foundryProjectEndpoint.value)
}
