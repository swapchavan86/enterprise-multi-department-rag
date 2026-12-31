[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^rg-rag-e2e-[a-z0-9-]+$')]
    [string]$ResourceGroupName,

    [Parameter(Mandatory = $true)]
    [scriptblock]$TestCommand,

    [Parameter(Mandatory = $true)]
    [ValidateSet("arm", "terraform")]
    [string]$IaC,

    [switch]$DeleteResourceGroup,

    [switch]$DeleteOnFailure,

    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

function Get-VerifiedPortfolioTestGroup {
    param([string]$Name, [string]$ExpectedIaC)

    if ($Name -notmatch '^rg-rag-e2e-[a-z0-9-]+$') {
        throw "Refusing to inspect a resource group without the rg-rag-e2e- prefix."
    }

    $raw = az group show --name $Name --output json --only-show-errors
    if ($LASTEXITCODE -ne 0 -or -not $raw) {
        throw "Resource group '$Name' could not be read. No cleanup was performed."
    }

    $group = $raw | ConvertFrom-Json
    $projectTag = $group.tags.'portfolio-project'
    $testTag = $group.tags.'portfolio-test'
    if ($projectTag -ne 'azure-multidept-rag' -or $testTag -ne 'true' -or $group.tags.'managed-by' -ne $ExpectedIaC) {
        throw "Refusing deletion: '$Name' portfolio ownership or IaC owner tags do not match."
    }
    return $group
}

$verifiedGroup = Get-VerifiedPortfolioTestGroup -Name $ResourceGroupName -ExpectedIaC $IaC

if ($DryRun) {
    Write-Host "DRY RUN: verified $($verifiedGroup.name) ($($verifiedGroup.location))."
    Write-Host "DRY RUN: E2E command would run: $TestCommand"
    if ($DeleteResourceGroup) {
        Write-Host "DRY RUN: resource group would be deleted after the E2E command."
    } else {
        Write-Host "DRY RUN: deletion is disabled; pass -DeleteResourceGroup to enable it."
    }
    return
}

$testExitCode = 0
$LASTEXITCODE = 0
try {
    Write-Host "Running portfolio E2E checks against resource group '$ResourceGroupName'."
    & $TestCommand
    if ($null -ne $LASTEXITCODE) {
        $testExitCode = $LASTEXITCODE
    }
} catch {
    Write-Host "E2E command failed: $($_.Exception.Message)"
    $testExitCode = 1
} finally {
    if ($DeleteResourceGroup -and ($testExitCode -eq 0 -or $DeleteOnFailure)) {
        # Re-read and re-validate immediately before the destructive operation.
        $null = Get-VerifiedPortfolioTestGroup -Name $ResourceGroupName -ExpectedIaC $IaC
        Write-Host "Deleting verified portfolio test resource group '$ResourceGroupName'."
        az group delete --name $ResourceGroupName --yes --only-show-errors
        if ($LASTEXITCODE -ne 0) {
            throw "Azure CLI failed to delete '$ResourceGroupName'."
        }
        Write-Host "Resource group deletion command completed."
    } elseif ($DeleteResourceGroup) {
        Write-Warning "E2E tests failed. Resource group retained for investigation. Pass -DeleteOnFailure only when deletion is explicitly intended."
    } else {
        Write-Warning "Resource group was retained. Pass -DeleteResourceGroup to delete it after a successful test run."
    }
}

exit $testExitCode
