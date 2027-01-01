# ADR 0003: Use Microsoft Entra ID and Managed Identity for Azure Service Authentication

## Status

Proposed. The implementation and IaC are present, but real-tenant authentication has not been performed and no separate architectural acceptance record was found. Inferred, confirm with author.

## Context

The application integrates with Blob Storage, Queue Storage, Azure AI Search and Azure AI Document Intelligence. Long-lived account keys and service API keys create distribution and rotation responsibilities. The Phase 3 implementation separates local emulator authentication from cloud authentication and adds a shared credential factory.

## Decision

Use `DefaultAzureCredential` through `backend/azure_credentials.py` for cloud-mode Azure SDK clients. The factory is lazy and process-local: the API process and ingestion worker process each reuse one credential wrapper within that process. It accepts optional `AZURE_CLIENT_ID` for a user-assigned managed identity; when it is absent, the deployed environment can use a system-assigned identity and local developers can use `az login`.

Cloud clients receive HTTPS service endpoints and a TokenCredential:

- Blob Storage uses `AZURE_STORAGE_BLOB_ENDPOINT`.
- Queue Storage uses `AZURE_STORAGE_QUEUE_ENDPOINT`.
- Azure AI Search uses `AZURE_SEARCH_ENDPOINT` for both query and index-management clients.
- Document Intelligence uses `AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT` and its custom subdomain configuration.

Cloud configuration validates required endpoints and rejects legacy Azure connection strings and service keys rather than silently falling back. Local mode continues to use the Azurite connection string, SQLite search and local model stand-ins. Gemini and Anthropic remain external provider credentials; this repository documents Key Vault as a hosting option but does not add a Key Vault runtime client.

The IaC assigns data-plane roles at resource scope. The workload identity receives Storage Blob Data Contributor, Storage Queue Data Contributor, Search Index Data Contributor, Search Service Contributor for index management, Cognitive Services User and Key Vault Secrets User. Optional developer assignments are empty by default and can be enabled with a principal object ID for `az login` testing.

## Alternatives

### Storage account keys and service API keys

Would be straightforward to configure but have broad access implications, require rotation and create secret-distribution risk. The cloud path explicitly rejects these settings.

### Explicit service principals with client secrets

Would work across deployment environments but requires secret creation, storage, rotation and failure handling. It duplicates identity lifecycle management that managed identity is intended to avoid.

### Separate credential implementations per service

Could expose service-specific options but would duplicate configuration and make local/cloud behavior inconsistent. The shared factory keeps identity selection in one place.

## Consequences

- Cloud access depends on correct Microsoft Entra role assignments and hosting identity configuration.
- Local developers need `az login` and, when using a user-assigned identity, `AZURE_CLIENT_ID`.
- Service-specific support for Entra authentication and Document Intelligence custom subdomains must be maintained.
- Removing key fallbacks makes misconfiguration fail earlier and makes migration from legacy `.env` files explicit.
- The API and worker each need identity access in their actual hosting environments; IaC configuration alone does not prove that access works.
- Azure authentication is not a substitute for external provider secret management; Gemini and Anthropic keys remain outside this decision.

## Revisit Triggers

- Azure service authentication requirements or SDK support change.
- Managed-identity hosting constraints make the current deployment model impractical.
- Tenant isolation or compliance rules require different identity boundaries.
- A required Azure service cannot support the expected TokenCredential flow.

## Verification Boundary

Automated tests mock the Azure SDK clients and credential factory. Terraform validation and ARM JSON validation were run. No real Azure tenant, managed identity, token, deployment or data-plane operation was used. Real-tenant authentication remains **NOT VERIFIED** until the manual checklist in the README is completed.
