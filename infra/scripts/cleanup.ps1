[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = "High")]
param(
    [Parameter(Mandatory = $true)][ValidatePattern('^rg-rag-e2e-[a-z0-9-]+$')][string]$ResourceGroupName,
    [Parameter(Mandatory = $true)][ValidateSet("arm","terraform")][string]$IaC,
    [switch]$DryRun
)
$ErrorActionPreference = "Stop"
$group = az group show --name $ResourceGroupName --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $group) { throw "Resource group not found. No cleanup performed." }
if ($group.tags.'portfolio-project' -ne "azure-multidept-rag" -or $group.tags.'portfolio-test' -ne "true" -or $group.tags.'managed-by' -ne $IaC) {
    throw "Refusing cleanup: portfolio ownership tags or selected IaC owner do not match."
}
$inventory = az resource list --resource-group $ResourceGroupName --output table
if ($LASTEXITCODE -ne 0) { throw "Could not read resource inventory." }
Write-Host "Target resource group: $ResourceGroupName"
Write-Host "IaC owner: $IaC"
Write-Host $inventory
if ($DryRun) { Write-Host "DRY RUN: no resources deleted."; return }
if ($PSCmdlet.ShouldProcess($ResourceGroupName, "Irreversibly delete dedicated portfolio test resource group")) {
    # Re-check immediately before deletion to reduce the chance of a stale or changed target.
    $latest = az group show --name $ResourceGroupName --output json | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or $latest.tags.'portfolio-project' -ne "azure-multidept-rag" -or $latest.tags.'portfolio-test' -ne "true" -or $latest.tags.'managed-by' -ne $IaC) {
        throw "Ownership re-validation failed. No cleanup performed."
    }
    az group delete --name $ResourceGroupName --yes --no-wait --only-show-errors
    if ($LASTEXITCODE -ne 0) { throw "Azure CLI could not submit the resource group deletion." }
    Write-Host "Deletion submitted. Verify completion with: az group exists --name $ResourceGroupName"
}
