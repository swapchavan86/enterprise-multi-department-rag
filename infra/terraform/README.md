# Terraform deployment

This implementation provisions the Azure infrastructure and Microsoft Entra application registrations for the Multi-Department RAG portfolio environment.

## Prerequisites

- Azure CLI authenticated to the target tenant and subscription: `az login`.
- Terraform 1.6+.
- The signed-in identity has permissions to create the Azure resources and role assignments (typically Contributor plus User Access Administrator at the target scope), and Microsoft Graph permissions/admin consent required by the AzureAD provider, including Group.ReadWrite.All to manage applications and app-role assignments.
- A globally unique storage account name and tenant-unique API identifier URI.

## Configure

```powershell
Copy-Item .\dev.tfvars.example .\dev.tfvars
# Edit dev.tfvars. Do not commit dev.tfvars or Terraform state.
terraform init
terraform fmt -recursive
terraform validate
terraform plan -var-file=dev.tfvars -out=rag.tfplan
```

Review the plan. Apply only to a dedicated portfolio resource group:

```powershell
terraform apply rag.tfplan
```

The root module creates the resource group, Storage Account and private container, ingestion/dead-letter queues, Azure AI Search, Document Intelligence, Key Vault, Log Analytics, Application Insights, a user-assigned workload identity and its data-plane RBAC assignments. It also creates the API and Streamlit Entra app registrations, API scope, six app roles, six default security groups and their app-role assignments, plus optional additional user/group role assignments.

## Outputs and cloud application configuration

```powershell
terraform output
terraform output -raw storage_blob_endpoint
terraform output -raw storage_queue_endpoint
terraform output -raw search_endpoint
terraform output -raw document_intelligence_endpoint
terraform output -raw managed_identity_client_id
```

Put the endpoints in the ignored root `.env` file and set:

- `AZURE_STORAGE_BLOB_ENDPOINT` from `storage_blob_endpoint`
- `AZURE_STORAGE_QUEUE_ENDPOINT` from `storage_queue_endpoint`
- `AZURE_SEARCH_ENDPOINT` from `search_endpoint`
- `AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT` from `document_intelligence_endpoint`
- `AZURE_CLIENT_ID` from `managed_identity_client_id` only when the process runs with that user-assigned identity
- `AZURE_BLOB_CONTAINER_NAME=documents`
- `AZURE_INGESTION_QUEUE_NAME=document-ingestion`
- `AZURE_INGESTION_DEADLETTER_QUEUE_NAME=document-ingestion-deadletter`
- `APPLICATIONINSIGHTS_CONNECTION_STRING` from its output if application telemetry is configured.

Set Gemini and Anthropic API keys separately; they are external provider credentials and are not provisioned by Azure IaC.

## Entra and role assignments

The current AzureAD provider identity must be allowed to create app registrations/service principals, create security groups and assign app roles. The deployment creates RAG-Administrators, RAG-Employees, RAG-IT, RAG-Health, RAG-HR and RAG-Finance; add users to these groups separately. If a group with one of these names already exists in the tenant, import it into this Terraform state or rename the group resource before applying. Use department security-group object IDs in `entra_role_assignments`; do not put user passwords or client secrets in Terraform. The frontend is a public client and does not require a client secret.

The workload managed identity receives Blob, Queue, Search data and service administration, Document Intelligence and Key Vault Secrets User roles. Set `developer_principal_object_id` to a user or group object ID to grant the corresponding minimum data-plane roles for local `az login` testing. It is empty by default; no developer assignment is created unless explicitly configured. Local Azurite development continues to use `APP_MODE=local` and `AZURE_STORAGE_CONNECTION_STRING=UseDevelopmentStorage=true`.

## Cleanup

```powershell
terraform plan -destroy -var-file=dev.tfvars -out=rag-destroy.tfplan
# Review the complete destroy plan before:
terraform apply rag-destroy.tfplan
```

Terraform destroy removes only resources tracked in this state. Entra application registrations and app-role assignments are also managed by this Terraform state. Back up state securely before destroy. Never reuse this state file for another environment.

## Important limitations

- The Azure AI Search index schema is created/updated by the application at startup; this infrastructure code creates the Search service, not the application index.
- Gemini and Anthropic are external SaaS providers. Their projects/API keys are configured outside Azure and are not created by this deployment.
- User/group objects and department memberships are tenant governance decisions. This deployment assigns roles to supplied object IDs; it does not create users or security groups.
- Network access is public for local development. Private endpoints, VNet integration, private DNS and network isolation are a separate production-hardening phase.
- Storage, Search and Document Intelligence local authentication are disabled by this module. The application uses Microsoft Entra ID in cloud mode and does not consume Terraform key outputs.
- Application Insights and Log Analytics are provisioned, but application SDK instrumentation and diagnostic settings are not enabled automatically by this module.
- ARM and Terraform are alternative deployment paths. Never deploy both into the same resource group.
