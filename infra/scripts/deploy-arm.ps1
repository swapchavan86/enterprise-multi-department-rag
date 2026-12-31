[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true)][string]$SubscriptionId,
    [Parameter(Mandatory = $true)][ValidatePattern('^rg-rag-e2e-[a-z0-9-]+$')][string]$ResourceGroupName,
    [string]$Location = "centralindia",
    [ValidateSet("dev", "test")][string]$Environment = "dev",
    [string]$ParametersFile = (Join-Path $PSScriptRoot "..\arm\parameters\dev.json"),
    [switch]$DeployEntraApplications,
    [string]$EntraTenantId,
    [string]$EntraProvisioningIdentityResourceId,
    [string]$EntraProvisioningIdentityClientId
)
$ErrorActionPreference = "Stop"
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$template = Join-Path $repoRoot "infra\arm\template.json"
if (-not (Test-Path $template)) { throw "ARM template not found: $template" }
if (-not (Test-Path $ParametersFile)) { throw "Parameters file not found: $ParametersFile" }
$params = Get-Content $ParametersFile -Raw | ConvertFrom-Json -AsHashtable
$params.parameters.environment = @{ value = $Environment }
$params.parameters.tags.value.environment = $Environment
if ($params.parameters.storageAccountName.value -match "^REPLACE_") { throw "Set a globally unique storageAccountName in $ParametersFile." }
if ($DeployEntraApplications) {
    if (-not $EntraTenantId -or -not $EntraProvisioningIdentityResourceId -or -not $EntraProvisioningIdentityClientId) {
        throw "Entra provisioning requires tenant ID and a pre-authorized user-assigned identity resource ID/client ID."
    }
    $params.parameters.deployEntraApplications = @{ value = $true }
    $params.parameters.entraTenantId = @{ value = $EntraTenantId }
    $params.parameters.entraProvisioningIdentityResourceId = @{ value = $EntraProvisioningIdentityResourceId }
    $params.parameters.entraProvisioningIdentityClientId = @{ value = $EntraProvisioningIdentityClientId }
}
if ($WhatIfPreference) {
    Write-Host "WHAT IF: would register Azure resource providers, create/validate $ResourceGroupName, run ARM what-if and request explicit DEPLOY confirmation."
    return
}
$tempParams = Join-Path ([IO.Path]::GetTempPath()) ("rag-arm-" + [guid]::NewGuid().ToString("N") + ".json")
try {
    $params | ConvertTo-Json -Depth 50 | Set-Content -Path $tempParams -Encoding utf8
    az account set --subscription $SubscriptionId
    if ($LASTEXITCODE -ne 0) { throw "Could not select Azure subscription." }
    foreach ($provider in @("Microsoft.Storage","Microsoft.Search","Microsoft.CognitiveServices","Microsoft.KeyVault","Microsoft.OperationalInsights","Microsoft.Insights","Microsoft.ManagedIdentity","Microsoft.Authorization")) {
        az provider register --namespace $provider --wait --only-show-errors
        if ($LASTEXITCODE -ne 0) { throw "Could not register resource provider $provider." }
    }
    $existing = az group exists --name $ResourceGroupName
    if ($LASTEXITCODE -ne 0) { throw "Could not check resource group." }
    if ($existing -ne "true") {
        if ($PSCmdlet.ShouldProcess($ResourceGroupName, "Create dedicated tagged resource group")) {
            az group create --name $ResourceGroupName --location $Location --tags project=azure-multidept-rag portfolio-project=azure-multidept-rag portfolio-test=true portfolio=true managed-by=arm environment=$Environment --only-show-errors | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "Resource group creation failed." }
        } else { return }
    }
    $group = az group show --name $ResourceGroupName --output json | ConvertFrom-Json
    if ($group.tags.'portfolio-project' -ne "azure-multidept-rag" -or $group.tags.'portfolio-test' -ne "true" -or $group.tags.'managed-by' -ne "arm") {
        throw "Resource group must carry portfolio-project, portfolio-test and managed-by=arm tags."
    }
    if ($PSCmdlet.ShouldProcess($ResourceGroupName, "Run ARM what-if and deploy Azure foundation")) {
        az deployment group what-if --resource-group $ResourceGroupName --template-file $template --parameters "@$tempParams" --only-show-errors
        if ($LASTEXITCODE -ne 0) { throw "ARM what-if failed." }
        $answer = Read-Host "Type DEPLOY to apply this ARM deployment"
        if ($answer -cne "DEPLOY") { Write-Host "Deployment cancelled."; return }
        az deployment group create --name ("rag-" + (Get-Date -Format "yyyyMMddHHmmss")) --resource-group $ResourceGroupName --template-file $template --parameters "@$tempParams" --only-show-errors --output json
        if ($LASTEXITCODE -ne 0) { throw "ARM deployment failed." }
    }
} finally {
    Remove-Item $tempParams -Force -ErrorAction SilentlyContinue
}
