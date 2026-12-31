output "resource_group_name" {
  value = azurerm_resource_group.main.name
}

output "resource_group_id" {
  value = azurerm_resource_group.main.id
}

output "storage_account_name" {
  value = azurerm_storage_account.main.name
}

output "storage_connection_string" {
  description = "Sensitive local-development connection string. Prefer Entra ID authentication and Key Vault in hosted deployments."
  value       = azurerm_storage_account.main.primary_connection_string
  sensitive   = true
}

output "storage_blob_endpoint" {
  value = azurerm_storage_account.main.primary_blob_endpoint
}

output "storage_queue_endpoint" {
  value = azurerm_storage_account.main.primary_queue_endpoint
}

output "search_service_name" {
  value = azurerm_search_service.main.name
}

output "search_endpoint" {
  value = "https://${azurerm_search_service.main.name}.search.windows.net"
}

output "search_admin_key" {
  description = "Sensitive local-development key. Prefer Entra ID data-plane authentication in hosted deployments."
  value       = azurerm_search_service.main.primary_key
  sensitive   = true
}

output "document_intelligence_endpoint" {
  value = azurerm_cognitive_account.document_intelligence.endpoint
}

output "document_intelligence_key" {
  value     = azurerm_cognitive_account.document_intelligence.primary_access_key
  sensitive = true
}

output "key_vault_name" {
  value = azurerm_key_vault.main.name
}

output "key_vault_uri" {
  value = azurerm_key_vault.main.vault_uri
}

output "application_insights_connection_string" {
  value     = azurerm_application_insights.main.connection_string
  sensitive = true
}

output "managed_identity_client_id" {
  value = azurerm_user_assigned_identity.workload.client_id
}

output "managed_identity_principal_id" {
  value = azurerm_user_assigned_identity.workload.principal_id
}
