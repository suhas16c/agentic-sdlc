param planName string
param functionAppName string
param location string
param storageAccountName string
param appInsightsConnectionString string
param cosmosEndpoint string
param bronzeAccountUrl string
param projectEndpoint string = ''
param tags object = {}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}

var storageKey = storage.listKeys().keys[0].value
var storageConnection = 'DefaultEndpointsProtocol=https;AccountName=${storage.name};AccountKey=${storageKey};EndpointSuffix=${environment().suffixes.storage}'

resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: planName
  location: location
  kind: 'linux'
  tags: tags
  sku: {
    name: 'Y1'
    tier: 'Dynamic'
  }
  properties: {
    reserved: true
  }
}

resource app 'Microsoft.Web/sites@2023-12-01' = {
  name: functionAppName
  location: location
  kind: 'functionapp,linux'
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    clientAffinityEnabled: false
    publicNetworkAccess: 'Enabled'
    siteConfig: {
      linuxFxVersion: 'Python|3.11'
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      alwaysOn: false
      appSettings: [
        {
          name: 'AzureWebJobsStorage'
          value: storageConnection
        }
        {
          name: 'FUNCTIONS_EXTENSION_VERSION'
          value: '~4'
        }
        {
          name: 'FUNCTIONS_WORKER_RUNTIME'
          value: 'python'
        }
        {
          name: 'APPLICATIONINSIGHTS_CONNECTION_STRING'
          value: appInsightsConnectionString
        }
        {
          name: 'COSMOS_ENDPOINT'
          value: cosmosEndpoint
        }
        {
          name: 'COSMOS_DATABASE'
          value: 'sdlc'
        }
        {
          name: 'BRONZE_ACCOUNT_URL'
          value: bronzeAccountUrl
        }
        {
          name: 'BRONZE_CONTAINER'
          value: 'bronze'
        }
        {
          name: 'KILL_SWITCH'
          value: 'false'
        }
        {
          name: 'AGENT_MODE'
          value: 'stub'
        }
        {
          name: 'RUN_TOKEN_CAP'
          value: '200000'
        }
        {
          name: 'ITERATION_CEILING'
          value: '5'
        }
        {
          name: 'REMEDIATION_CEILING'
          value: '3'
        }
        {
          name: 'GATE_ESCALATE_HOURS'
          value: '24'
        }
        {
          name: 'GATE_PARK_HOURS'
          value: '72'
        }
        {
          name: 'HEARTBEAT_STALE_MINUTES'
          value: '5'
        }
        {
          name: 'PROJECT_ENDPOINT'
          value: projectEndpoint
        }
        {
          name: 'MODEL_DEFAULT'
          value: 'gpt-5-mini'
        }
        {
          name: 'MODEL_REASON'
          value: 'gpt-5'
        }
        {
          name: 'JIRA_BASE_URL'
          value: ''
        }
        {
          name: 'READY_STATUS'
          value: 'Ready for Agent'
        }
        {
          name: 'GATE2_STATUS'
          value: 'Gate 2 Approved'
        }
        {
          name: 'GATE3_STATUS'
          value: 'Gate 3 Approved'
        }
      ]
    }
  }
}

output functionAppName string = app.name
output principalId string = app.identity.principalId
output defaultHostName string = app.properties.defaultHostName
