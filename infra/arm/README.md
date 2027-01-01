# ARM deployment

ARM is one of the two alternative deployment engines for the portfolio infrastructure. It deploys into a dedicated resource group created by the deployment script.

## Prerequisites

- Azure CLI and PowerShell 7+.
- `az login` to the target tenant.
- Permissions to create resources and role assignments (Contributor plus User Access Administrator, or equivalent).
- A globally unique Storage Account name and Key Vault name.

Edit `parameters/dev.json`, especially `storageAccountName`, before deployment.

## Preview and deploy

```powershell
az login
.\infra\scripts\deploy-arm.ps1 -SubscriptionId "<subscription-id>" -ResourceGroupName "rg-rag-e2e-dev"
```

The script creates the tagged resource group if absent, verifies its ownership tags, runs ARM what-if, and requires typing `DEPLOY` before applying the template.

To provision Entra applications from the ARM deployment script, set `-DeployEntraApplications` and supply tenant ID plus a user-assigned identity that already has the required Microsoft Graph application permissions with admin consent: Application.ReadWrite.All, AppRoleAssignment.ReadWrite.All and Group.ReadWrite.All. The deployment creates six default RAG security groups and assigns their matching API app roles. The identity must be pre-authorized; the template does not grant Graph tenant-wide privileges to itself.

## Resources

Resource Group, Storage Account, private Blob containers, ingestion/dead-letter queues, Azure AI Search, Document Intelligence, Key Vault (RBAC mode), Log Analytics, Application Insights, user-assigned managed identity and data-plane RBAC assignments.

## Outputs

Deployment outputs include service endpoints, resource names, Key Vault URI, monitoring identifiers and workload identity IDs. Resource keys are intentionally not emitted. Configure cloud mode with the endpoint outputs and use `az login` or the deployed managed identity through `DefaultAzureCredential`; local Azurite development remains a separate `APP_MODE=local` path.

## Cleanup

```powershell
.\infra\scripts\cleanup.ps1 -ResourceGroupName "rg-rag-e2e-dev" -IaC arm -DryRun
.\infra\scripts\cleanup.ps1 -ResourceGroupName "rg-rag-e2e-dev" -IaC arm -WhatIf
.\infra\scripts\cleanup.ps1 -ResourceGroupName "rg-rag-e2e-dev" -IaC arm
```

Cleanup deletes the entire dedicated resource group. Entra app registrations and security groups are tenant-scoped and are not deleted by ARM resource-group deletion. Remove them separately when required.

## Limitations

- ARM deployment is resource-group scoped; the script creates the resource group first.
- ARM Entra provisioning requires an externally pre-authorized user-assigned identity with Microsoft Graph application roles and admin consent.
- Application index schema, Gemini/Anthropic provider projects and API keys are outside ARM scope.
- Public network access remains enabled for localhost development. Private networking is a separate hardening phase.
