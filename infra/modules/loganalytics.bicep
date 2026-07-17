param name string
param location string
param dailyQuotaGb string
param tags object = {}

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: name
  location: location
  tags: tags
  properties: {
    retentionInDays: 30
    features: {
      enableLogAccessUsingOnlyResourcePermissions: true
    }
    workspaceCapping: {
      dailyQuotaGb: json(dailyQuotaGb)
    }
    sku: {
      name: 'PerGB2018'
    }
  }
}

output workspaceResourceId string = workspace.id
output workspaceName string = workspace.name
