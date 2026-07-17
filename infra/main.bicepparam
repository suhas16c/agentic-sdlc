using './main.bicep'

param envName = 'asdlc'
param location = 'australiaeast'
param deployFoundry = false
param foundryLocation = 'eastus2'
param cosmosFreeTier = true
param logDailyCapGb = '0.2'
param gpt5MiniCapacity = 10
param gpt5Capacity = 5
