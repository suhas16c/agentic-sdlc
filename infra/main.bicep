targetScope = 'subscription'

@description('Short environment name used in resource names.')
param envName string = 'asdlc'

@description('Primary Azure region for the personal-scale platform.')
param location string = 'australiaeast'

@description('Deploy optional Microsoft Foundry resources and token-billed model deployments.')
param deployFoundry bool = false

@description('Foundry/model availability varies by region; eastus2 is separate deliberately.')
param foundryLocation string = 'eastus2'

@description('Only one Cosmos DB free-tier account is allowed per subscription.')
param cosmosFreeTier bool = true

param logDailyCapGb string = '0.2'

@minValue(1)
param gpt5MiniCapacity int = 10

@minValue(1)
param gpt5Capacity int = 5

param tags object = {
  application: 'agentic-sdlc'
  environment: envName
  costPosture: 'personal-consumption'
}

var suffix = uniqueString(subscription().id, envName)
var resourceGroupName = 'rg-${envName}'
var logAnalyticsName = 'log-${envName}-${suffix}'
var appInsightsName = 'appi-${envName}-${suffix}'
var storageAccountName = take(toLower(replace('st${envName}${suffix}', '-', '')), 24)
var cosmosAccountName = toLower('cosmos-${envName}-${suffix}')
var planName = 'plan-${envName}-${suffix}'
var functionAppName = 'func-${envName}-${suffix}'
var foundryAccountName = toLower('ai-${envName}-${suffix}')
var foundryProjectName = 'project-${envName}'

resource resourceGroup 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: resourceGroupName
  location: location
  tags: tags
}

module logAnalytics 'modules/loganalytics.bicep' = {
  name: 'loganalytics-${envName}'
  scope: resourceGroup
  params: {
    name: logAnalyticsName
    location: location
    dailyQuotaGb: logDailyCapGb
    tags: tags
  }
}

module appInsights 'modules/appinsights.bicep' = {
  name: 'appinsights-${envName}'
  scope: resourceGroup
  params: {
    name: appInsightsName
    location: location
    workspaceResourceId: logAnalytics.outputs.workspaceResourceId
    tags: tags
  }
}

module storage 'modules/storage.bicep' = {
  name: 'storage-${envName}'
  scope: resourceGroup
  params: {
    name: storageAccountName
    location: location
    tags: tags
  }
}

module cosmos 'modules/cosmos.bicep' = {
  name: 'cosmos-${envName}'
  scope: resourceGroup
  params: {
    name: cosmosAccountName
    location: location
    enableFreeTier: cosmosFreeTier
    tags: tags
  }
}

module functions 'modules/functions.bicep' = {
  name: 'functions-${envName}'
  scope: resourceGroup
  params: {
    planName: planName
    functionAppName: functionAppName
    location: location
    storageAccountName: storage.outputs.storageAccountName
    appInsightsConnectionString: appInsights.outputs.connectionString
    cosmosEndpoint: cosmos.outputs.endpoint
    bronzeAccountUrl: storage.outputs.blobEndpoint
    projectEndpoint: deployFoundry ? foundry!.outputs.projectEndpoint : ''
    tags: tags
  }
}

module rbac 'modules/rbac.bicep' = {
  name: 'rbac-${envName}'
  scope: resourceGroup
  params: {
    principalId: functions.outputs.principalId
    storageAccountName: storage.outputs.storageAccountName
    cosmosAccountName: cosmos.outputs.cosmosAccountName
  }
}

module foundry 'modules/foundry.bicep' = if (deployFoundry) {
  name: 'foundry-${envName}'
  scope: resourceGroup
  params: {
    accountName: foundryAccountName
    projectName: foundryProjectName
    location: foundryLocation
    gpt5MiniCapacity: gpt5MiniCapacity
    gpt5Capacity: gpt5Capacity
    tags: tags
  }
}

output resourceGroupName string = resourceGroup.name
output functionAppName string = functions.outputs.functionAppName
output storageAccountName string = storage.outputs.storageAccountName
output cosmosAccountName string = cosmos.outputs.cosmosAccountName
output foundryProjectEndpoint string = deployFoundry ? foundry!.outputs.projectEndpoint : ''
