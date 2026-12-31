# Azure Multi-Department RAG - cleanup
# Removes only this project's dedicated, ownership-tagged resource group.
# Supports either ARM or Terraform deployment. Does not delete tenant-wide Entra objects.

[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = "High")]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^rg-rag-e2e-[a-z0-9-]+$')]
    [string]$ResourceGroupName,

    [Parameter(Mandatory = $true)]
    [ValidateSet("arm", "terraform")]
    [string]$IaC,

    [switch]$DryRun,

    # Optional: also destroy the Entra app registrations and groups managed by
    # this Terraform state. Requires a valid local Terraform state and Graph permissions.
    [switch]$DestroyTerraformEntra
)

$ErrorActionPreference = "Stop"

function Invoke-AzJson {
    param([Parameter(Mandatory = $true)][string[]]$Arguments)
    $raw = & az @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Azure CLI failed: az $($Arguments -join ' ')"
    }
    if (-not $raw) { return $null }
    return ($raw | ConvertFrom-Json)
}

# Confirm signed-in account and selected subscription.
$account = Invoke-AzJson -Arguments @("account", "show", "--output", "json")
Write-Host "Azure account: $($account.user.name)"
Write-Host "Subscription:  $($account.name) [$($account.id)]"

# Validate the exact target group and project ownership tags.
$group = Invoke-AzJson -Arguments @("group", "show", "--name", $ResourceGroupName, "--output", "json")
if (-not $group) { throw "Resource group not found. No cleanup performed." }

$tags = $group.tags
if ($tags.'portfolio-project' -ne "azure-multidept-rag" -or
    $tags.'portfolio-test' -ne "true" -or
    $tags.'managed-by' -ne $IaC) {
    throw "Refusing cleanup: expected portfolio-project=azure-multidept-rag, portfolio-test=true and managed-by=$IaC."
}

# Show exact contents before any destructive action.
$resources = Invoke-AzJson -Arguments @("resource", "list", "--resource-group", $ResourceGroupName, "--output", "json")
Write-Host "`nTarget resource group: $ResourceGroupName"
Write-Host "Deployment owner:      $IaC"
Write-Host "Location:              $($group.location)"
Write-Host "`nResources to be deleted:"
if ($resources.Count -eq 0) {
    Write-Host "  No ARM resources found in the group."
} else {
    $resources | Select-Object name, type, location | Format-Table -AutoSize
}

if ($IaC -eq "terraform") {
    $terraformDir = Join-Path $PSScriptRoot "..\terraform"
    $stateFile = Join-Path $terraformDir "terraform.tfstate"
    if (Test-Path $stateFile) {
        Write-Host "`nTerraform state file found: $stateFile"
        Write-Host "Resource-group deletion will remove Azure resources even if state is absent."
        Write-Host "Use terraform destroy separately when you need Terraform-managed Entra objects removed too."
    } else {
        Write-Warning "Local terraform.tfstate not found. Group deletion will still remove resources in this resource group, but Terraform-managed Entra app registrations/groups may remain."
    }
}

if ($DestroyTerraformEntra) {
    if ($IaC -ne "terraform") {
        throw "-DestroyTerraformEntra is valid only with -IaC terraform. ARM cleanup does not manage Entra objects here."
    }
    $terraformDir = Join-Path $PSScriptRoot "..\terraform"
    $varFile = Join-Path $terraformDir "dev.tfvars"
    if (-not (Test-Path $varFile)) {
        throw "Terraform var file not found: $varFile. Cannot safely destroy Terraform-managed Entra objects."
    }
    throw "Run the explicit Terraform destroy workflow documented in infra/terraform/README.md after reviewing its plan; this script intentionally does not combine tenant-scope Entra deletion with resource-group deletion."
}

if ($DryRun) {
    Write-Host "`nDRY RUN: no resources were deleted."
    return
}

$confirmation = "DELETE $ResourceGroupName"
Write-Host "`nThis permanently deletes the resource group and everything inside it."
Write-Host "It does not delete Entra app registrations, service principals or security groups."
$typed = Read-Host "To continue, type exactly: $confirmation"
if ($typed -cne $confirmation) {
    Write-Host "Cleanup cancelled. No resources were deleted."
    return
}

# Re-check the ownership tags immediately before deletion.
$latest = Invoke-AzJson -Arguments @("group", "show", "--name", $ResourceGroupName, "--output", "json")
if ($latest.tags.'portfolio-project' -ne "azure-multidept-rag" -or
    $latest.tags.'portfolio-test' -ne "true" -or
    $latest.tags.'managed-by' -ne $IaC) {
    throw "Ownership re-validation failed. No cleanup performed."
}

if ($PSCmdlet.ShouldProcess($ResourceGroupName, "Delete the complete dedicated Azure resource group")) {
    & az group delete --name $ResourceGroupName --yes --no-wait --only-show-errors
    if ($LASTEXITCODE -ne 0) { throw "Azure CLI could not submit resource group deletion." }
    Write-Host "`nDeletion submitted. Check completion with:"
    Write-Host "az group exists --name $ResourceGroupName"
}
