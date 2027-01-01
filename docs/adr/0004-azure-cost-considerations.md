# ADR 0004: Azure Infrastructure Cost Model and Workload Assumptions

## Status

Proposed. This ADR records an IaC-based cost model, not a billing estimate or production commitment. Inferred, confirm with author.

## Context

The repository contains Terraform and ARM deployment definitions, but no measured workload, Azure billing export or tenant-specific price agreement. Azure pricing varies by region, currency, agreement and usage. The cost model must therefore identify billable dimensions and avoid presenting unverified figures as actual monthly charges.

## Decision

Use the current Terraform configuration as the primary inventory and ARM as a parity check. Record service, region, SKU, billing unit and workload quantity separately. Use `TBD` when the official pricing page requires a selected account, region, currency or usage value that is not available in this repository.

## Current IaC Configuration

| Azure Service | IaC Resource | Region | SKU/configuration | Billing unit | Verification |
|---|---|---|---|---|---|
| Storage Account | `azurerm_storage_account.main` | `centralindia` | StorageV2, Standard, LRS, Hot | Capacity, transactions, data retrieval/transfer | Configuration verified; price TBD |
| Azure AI Search | `azurerm_search_service.main` | `centralindia` | Basic, 1 replica, 1 partition, semantic search `free` | Search service capacity | Configuration verified; price TBD |
| Document Intelligence | `azurerm_cognitive_account.document_intelligence` | `centralindia` | FormRecognizer, S0, custom subdomain | Pages processed / service meter | Configuration verified; price TBD |
| Key Vault | `azurerm_key_vault.main` | `centralindia` | Standard, RBAC enabled | Secret/key operations | Configuration verified; price TBD |
| Log Analytics | `azurerm_log_analytics_workspace.main` | `centralindia` | `PerGB2018`, 30-day retention | Data ingestion and retention | Configuration verified; price TBD |
| Application Insights | `azurerm_application_insights.main` | `centralindia` | Workspace-based web component | Telemetry ingestion and retention | Configuration verified; price TBD |
| Managed Identity | `azurerm_user_assigned_identity.workload` | `centralindia` | User-assigned identity | No workload quantity defined | Price treatment TBD |

Terraform also creates a resource group, Blob container, two queues, diagnostics and Entra application/group resources. The application runtime host is not provisioned by these files, so compute/hosting cost is excluded.

## Workload Assumptions

The repository does not define measured values for indexed document count, average document size, monthly ingestion count, chunks per document, archive growth, query volume, Document Intelligence pages, model tokens, telemetry volume or Key Vault operations. These are therefore `TBD`, not assumed production values.

Illustrative formulas, requiring author-confirmed quantities, are:

- Storage: `(GB-month × official LRS capacity price) + transactions + retrieval/egress charges`.
- Search: `(replicas × partitions × Basic unit price per month)` plus any applicable data-transfer charges.
- Document Intelligence: `(pages processed ÷ 1,000 × official S0 page price)`.
- Log Analytics/Application Insights: `(GB ingested × ingestion price) + retention beyond included allowance + exports/alerts if used`.
- Key Vault: `(secret/key operations ÷ 10,000 × official operation price)`.

No monthly total is calculated because the required regional prices and workload quantities are not sufficiently verified. A misleading total would be less useful than explicit `TBD` values.

## Consequences

- The ADR is transparent about what is configured and what is unknown, but it does not provide a single monthly total.
- A useful estimate requires author-confirmed workload quantities and a pricing context selected in the Azure calculator or billing agreement.
- Fixed-capacity and usage-based components remain distinguishable for later budgeting.
- Cost changes can be reviewed against IaC changes rather than against an undocumented hypothetical architecture.

## Pricing Methodology and Sources

Pricing research was performed on 2027-01-01 using official Microsoft sources. The pages state that prices vary by region, currency, agreement and exchange rate; automated retrieval did not provide a sufficiently specific Central India unit price for this repository’s account context. The relevant sources are:

- [Azure pricing calculator](https://azure.microsoft.com/pricing/calculator/)
- [Azure Storage pricing](https://azure.microsoft.com/pricing/details/storage/)
- [Azure AI Search pricing](https://azure.microsoft.com/pricing/details/search/)
- [Azure Document Intelligence pricing](https://azure.microsoft.com/pricing/details/document-intelligence/)
- [Azure Key Vault pricing](https://azure.microsoft.com/pricing/details/key-vault/)
- [Azure Monitor pricing](https://azure.microsoft.com/pricing/details/monitor/)
- [Azure Log Analytics pricing](https://azure.microsoft.com/pricing/details/log-analytics/)

The cost currency is **TBD**. The pricing pages support currency/region selection, but no signed-in subscription or billing agreement was used. No third-party price was used as a substitute.

## Fixed Costs

The Search service capacity is the most obvious capacity-style cost component, but its official Central India price is `TBD` without a validated pricing context. Key Vault, Storage, Document Intelligence and monitoring costs depend on their service meters and usage. Managed identity, resource group, queues and containers do not have a verified standalone monthly figure in this analysis.

## Variable Costs

Storage transactions and data retrieval, Document Intelligence pages, telemetry ingestion/retention, Key Vault operations and network transfer vary with workload. Search capacity is configured in IaC, while query volume and transfer remain workload-dependent.

## External Model Provider Costs

Gemini and Anthropic API keys are configured outside Azure IaC. Their token pricing, model selection, discounts and monthly usage are not Azure infrastructure costs and are not estimated here. The application can record optional token cost metadata when configured, but the repository does not contain measured token volumes or provider billing data.

## Excluded Costs

Excluded items include API/worker hosting, container or VM compute, networking/private endpoints, bandwidth, support plans, Microsoft Entra licensing, Azure Firewall/NAT, alert notification charges, external model-provider charges, taxes, discounts, reserved capacity and tenant-specific negotiated rates.

## Unverified Items and TBD Values

- Central India unit prices for every configured SKU: `TBD`.
- Billing currency and agreement: `TBD`.
- Storage GB-month, transaction and retrieval quantities: `TBD`.
- Search query volume and transfer: `TBD`.
- Document Intelligence pages: `TBD`.
- Monitoring ingestion and retention volume: `TBD`.
- Key Vault operations: `TBD`.
- Actual monthly expenditure: `NOT VERIFIED`.

## Alternatives

- A different Azure AI Search tier could change capacity, feature availability and unit cost.
- Azure Service Bus could add messaging features but would change both operational and cost assumptions.
- Storage redundancy or access-tier changes could trade availability and retrieval economics against capacity cost.

## Cost Optimization Considerations

Use measured document/query/page/log volumes before selecting capacity, review Search replicas and partitions against actual latency needs, apply telemetry sampling and retention controls, avoid unnecessary archive retrieval, and revisit provider/model usage separately from Azure infrastructure. Any change must be evaluated against security, durability and retrieval requirements.

## Revisit Triggers

- Region, SKU, replica count or partition count changes.
- Actual billing data becomes available.
- Document, query, page, token or telemetry volume changes materially.
- New Azure resources or hosting components are introduced.
- Official pricing meters or service tiers change.
