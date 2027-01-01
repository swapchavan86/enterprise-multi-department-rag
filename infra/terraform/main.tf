locals {
  suffix             = var.environment
  rg_name            = var.resource_group_name != "" ? var.resource_group_name : "rg-rag-e2e-${local.suffix}"
  search_name        = var.search_service_name != "" ? var.search_service_name : "srch-mdrag-${local.suffix}"
  di_name            = var.document_intelligence_name != "" ? var.document_intelligence_name : "di-mdrag-${local.suffix}"
  kv_name            = var.key_vault_name != "" ? var.key_vault_name : "kv-mdrag-${local.suffix}"
  app_insights_name  = var.app_insights_name != "" ? var.app_insights_name : "appi-mdrag-${local.suffix}"
  log_analytics_name = var.log_analytics_name != "" ? var.log_analytics_name : "law-mdrag-${local.suffix}"
  identity_name      = var.managed_identity_name != "" ? var.managed_identity_name : "id-mdrag-${local.suffix}"

  required_tags = {
    project           = "azure-multidept-rag"
    portfolio-project = "azure-multidept-rag"
    portfolio-test    = "true"
    environment       = var.environment
    managed-by        = "terraform"
    portfolio         = "true"
  }
  tags = merge(var.tags, local.required_tags)

  blob_containers = toset(["documents"])
  queues          = toset(["document-ingestion", "document-ingestion-deadletter"])
  developer_roles = var.developer_principal_object_id == "" ? {} : {
    storage_blob          = { scope = azurerm_storage_account.main.id, role = "Storage Blob Data Contributor" }
    storage_queue         = { scope = azurerm_storage_account.main.id, role = "Storage Queue Data Contributor" }
    search_data           = { scope = azurerm_search_service.main.id, role = "Search Index Data Contributor" }
    search_service        = { scope = azurerm_search_service.main.id, role = "Search Service Contributor" }
    document_intelligence = { scope = azurerm_cognitive_account.document_intelligence.id, role = "Cognitive Services User" }
  }
}

resource "azurerm_resource_group" "main" {
  name     = local.rg_name
  location = var.location
  tags     = local.tags
}

resource "azurerm_storage_account" "main" {
  name                            = var.storage_account_name
  resource_group_name             = azurerm_resource_group.main.name
  location                        = azurerm_resource_group.main.location
  account_tier                    = "Standard"
  account_replication_type        = var.storage_replication_type
  account_kind                    = "StorageV2"
  access_tier                     = "Hot"
  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false
  default_to_oauth_authentication = true
  public_network_access           = var.public_network_access_enabled ? "Enabled" : "Disabled"
  network_rules {
    default_action = "Deny"
    ip_rules       = var.storage_allowed_ip_ranges
    bypass         = ["AzureServices"]
  }
  blob_properties {
    versioning_enabled = true
    delete_retention_policy {
      days = 7
    }
    container_delete_retention_policy {
      days = 7
    }
  }
  tags = local.tags
}

resource "azurerm_storage_container" "containers" {
  for_each              = local.blob_containers
  name                  = each.value
  storage_account_id    = azurerm_storage_account.main.id
  container_access_type = "private"
}

resource "azurerm_storage_queue" "queues" {
  for_each           = local.queues
  name               = each.value
  storage_account_id = azurerm_storage_account.main.id
}

resource "azurerm_search_service" "main" {
  name                          = local.search_name
  resource_group_name           = azurerm_resource_group.main.name
  location                      = azurerm_resource_group.main.location
  sku                           = var.search_sku
  replica_count                 = 1
  partition_count               = 1
  hosting_mode                  = "default"
  public_network_access_enabled = var.public_network_access_enabled
  local_authentication_enabled  = false
  semantic_search_sku           = "free"
  tags                          = local.tags
}

resource "azurerm_cognitive_account" "document_intelligence" {
  name                          = local.di_name
  resource_group_name           = azurerm_resource_group.main.name
  location                      = azurerm_resource_group.main.location
  kind                          = "FormRecognizer"
  sku_name                      = var.document_intelligence_sku
  custom_subdomain_name         = local.di_name
  public_network_access_enabled = var.public_network_access_enabled
  local_auth_enabled            = false
  tags                          = local.tags
}

resource "azurerm_user_assigned_identity" "workload" {
  name                = local.identity_name
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  tags                = local.tags
}

resource "azurerm_key_vault" "main" {
  name                          = local.kv_name
  location                      = azurerm_resource_group.main.location
  resource_group_name           = azurerm_resource_group.main.name
  tenant_id                     = var.tenant_id
  sku_name                      = "standard"
  rbac_authorization_enabled    = true
  soft_delete_retention_days    = 7
  purge_protection_enabled      = true
  public_network_access_enabled = var.public_network_access_enabled
  network_acls {
    bypass         = "AzureServices"
    default_action = "Deny"
    ip_rules       = var.storage_allowed_ip_ranges
  }
  tags = local.tags
}

resource "azurerm_log_analytics_workspace" "main" {
  name                = local.log_analytics_name
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  sku                 = "PerGB2018"
  retention_in_days   = var.log_retention_days
  tags                = local.tags
}

resource "azurerm_application_insights" "main" {
  name                = local.app_insights_name
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  workspace_id        = azurerm_log_analytics_workspace.main.id
  application_type    = "web"
  retention_in_days   = var.log_retention_days
  tags                = local.tags
}

# The user-assigned identity is the workload identity for a future Azure-hosted API/worker.
# Local VS Code execution continues to use the signed-in developer identity and its own RBAC.
resource "azurerm_role_assignment" "storage_blob" {
  scope                = azurerm_storage_account.main.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.workload.principal_id
}

resource "azurerm_role_assignment" "storage_queue" {
  scope                = azurerm_storage_account.main.id
  role_definition_name = "Storage Queue Data Contributor"
  principal_id         = azurerm_user_assigned_identity.workload.principal_id
}

resource "azurerm_role_assignment" "search_data" {
  scope                = azurerm_search_service.main.id
  role_definition_name = "Search Index Data Contributor"
  principal_id         = azurerm_user_assigned_identity.workload.principal_id
}

resource "azurerm_role_assignment" "document_intelligence" {
  scope                = azurerm_cognitive_account.document_intelligence.id
  role_definition_name = "Cognitive Services User"
  principal_id         = azurerm_user_assigned_identity.workload.principal_id
}

resource "azurerm_role_assignment" "key_vault_secrets" {
  scope                = azurerm_key_vault.main.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_user_assigned_identity.workload.principal_id
}

resource "azurerm_monitor_diagnostic_setting" "search" {
  name                       = "send-search-logs-to-law"
  target_resource_id         = azurerm_search_service.main.id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id

  enabled_log {
    category = "OperationLogs"
  }

  enabled_metric {
    category = "AllMetrics"
  }
}

resource "azurerm_monitor_diagnostic_setting" "document_intelligence" {
  name                       = "send-document-intelligence-logs-to-law"
  target_resource_id         = azurerm_cognitive_account.document_intelligence.id
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id

  enabled_log {
    category = "Audit"
  }

  enabled_log {
    category = "RequestResponse"
  }

  enabled_metric {
    category = "AllMetrics"
  }
}

resource "azurerm_role_assignment" "search_service" {
  scope                = azurerm_search_service.main.id
  role_definition_name = "Search Service Contributor"
  principal_id         = azurerm_user_assigned_identity.workload.principal_id
}

resource "azurerm_role_assignment" "developer" {
  for_each             = local.developer_roles
  scope                = each.value.scope
  role_definition_name = each.value.role
  principal_id         = var.developer_principal_object_id
}
