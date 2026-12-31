[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true)][string]$SubscriptionId,
    [Parameter(Mandatory = $true)][string]$TenantId,
    [string]$VarFile = (Join-Path $PSScriptRoot "..\terraform\dev.tfvars"),
    [switch]$AutoApprove
)
$ErrorActionPreference = "Stop"
$terraformDir = Resolve-Path (Join-Path $PSScriptRoot "..\terraform")
if (-not (Test-Path $VarFile)) { throw "Create and configure $VarFile from dev.tfvars.example first." }
az account set --subscription $SubscriptionId
if ($LASTEXITCODE -ne 0) { throw "Could not select Azure subscription." }
$env:ARM_SUBSCRIPTION_ID = $SubscriptionId
$env:ARM_TENANT_ID = $TenantId
foreach ($provider in @("Microsoft.Storage","Microsoft.Search","Microsoft.CognitiveServices","Microsoft.KeyVault","Microsoft.OperationalInsights","Microsoft.Insights","Microsoft.ManagedIdentity","Microsoft.Authorization")) {
    az provider register --namespace $provider --wait --only-show-errors
    if ($LASTEXITCODE -ne 0) { throw "Could not register resource provider $provider." }
}
Push-Location $terraformDir
try {
    terraform init -input=false
    if ($LASTEXITCODE -ne 0) { throw "terraform init failed." }
    terraform fmt -check -recursive
    if ($LASTEXITCODE -ne 0) { throw "Terraform formatting check failed. Run terraform fmt -recursive." }
    terraform validate
    if ($LASTEXITCODE -ne 0) { throw "terraform validate failed." }
    $plan = Join-Path $terraformDir "rag.tfplan"
    terraform plan -input=false -var-file=$VarFile -out=$plan
    if ($LASTEXITCODE -ne 0) { throw "terraform plan failed." }
    if ($AutoApprove) {
        if (-not $PSCmdlet.ShouldProcess($terraformDir, "Apply reviewed Terraform plan")) { return }
        terraform apply -input=false $plan
    } else {
        $answer = Read-Host "Review the plan above. Type APPLY to create Azure resources"
        if ($answer -cne "APPLY") { Write-Host "Apply cancelled. Plan retained at $plan"; return }
        terraform apply -input=false $plan
    }
    if ($LASTEXITCODE -ne 0) { throw "terraform apply failed." }
    terraform output
} finally {
    Pop-Location
}
