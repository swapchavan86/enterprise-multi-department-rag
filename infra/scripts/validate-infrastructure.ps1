[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][ValidatePattern('^rg-rag-e2e-[a-z0-9-]+$')][string]$ResourceGroupName,
    [Parameter(Mandatory = $true)][ValidateSet("arm","terraform")][string]$IaC
)
$ErrorActionPreference = "Stop"
$group = az group show --name $ResourceGroupName --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $group) { throw "Resource group not found." }
if ($group.tags.'portfolio-project' -ne "azure-multidept-rag" -or $group.tags.'portfolio-test' -ne "true" -or $group.tags.'managed-by' -ne $IaC) {
    throw "Resource group ownership/IaC tags do not match the selected portfolio deployment."
}
$resources = az resource list --resource-group $ResourceGroupName --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "Could not list resources." }
$types = @($resources | ForEach-Object { $_.type } | Sort-Object -Unique)
$required = @(
    "Microsoft.Storage/storageAccounts",
    "Microsoft.Search/searchServices",
    "Microsoft.CognitiveServices/accounts",
    "Microsoft.KeyVault/vaults",
    "Microsoft.ManagedIdentity/userAssignedIdentities",
    "Microsoft.OperationalInsights/workspaces",
    "Microsoft.Insights/components"
)
$missing = @($required | Where-Object { $_ -notin $types })
$result = [ordered]@{
    resourceGroup = $ResourceGroupName
    iac = $IaC
    resourceCount = $resources.Count
    resourceTypes = $types
    missingResourceTypes = $missing
    validation = if ($missing.Count -eq 0) { "passed" } else { "incomplete" }
}
$result | ConvertTo-Json -Depth 5
if ($missing.Count -gt 0) { exit 1 }
