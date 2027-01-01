variable "subscription_id" {
  description = "Azure subscription ID."
  type        = string
}

variable "tenant_id" {
  description = "Microsoft Entra tenant ID."
  type        = string
}

variable "location" {
  description = "Azure region for the portfolio environment."
  type        = string
  default     = "centralindia"
}

variable "environment" {
  description = "Short environment label used in this disposable portfolio deployment."
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "test"], var.environment)
    error_message = "environment must be dev or test for this disposable portfolio deployment."
  }
}

variable "resource_group_name" {
  description = "Dedicated disposable resource group name."
  type        = string
  default     = ""

  validation {
    condition     = var.resource_group_name == "" || can(regex("^rg-rag-e2e-[a-z0-9-]+$", var.resource_group_name))
    error_message = "resource_group_name must use the dedicated rg-rag-e2e- prefix."
  }
}

variable "storage_account_name" {
  description = "Globally unique 3-24 character lowercase storage account name."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{3,24}$", var.storage_account_name))
    error_message = "storage_account_name must be 3-24 lowercase letters or digits."
  }
}

variable "search_service_name" {
  description = "Globally unique Azure AI Search service name."
  type        = string
  default     = ""

  validation {
    condition     = var.search_service_name == "" || can(regex("^[a-z0-9-]{2,60}$", var.search_service_name))
    error_message = "search_service_name must be 2-60 lowercase letters, digits or hyphens."
  }
}

variable "document_intelligence_name" {
  description = "Globally unique Document Intelligence account name."
  type        = string
  default     = ""

  validation {
    condition     = var.document_intelligence_name == "" || can(regex("^[a-z0-9-]{2,60}$", var.document_intelligence_name))
    error_message = "document_intelligence_name must be 2-60 lowercase letters, digits or hyphens."
  }
}

variable "key_vault_name" {
  description = "Globally unique 3-24 character Key Vault name."
  type        = string
  default     = ""

  validation {
    condition     = var.key_vault_name == "" || can(regex("^[a-z0-9-]{3,24}$", var.key_vault_name))
    error_message = "key_vault_name must be 3-24 lowercase letters, digits or hyphens."
  }
}

variable "app_insights_name" {
  description = "Application Insights component name."
  type        = string
  default     = ""
}

variable "log_analytics_name" {
  description = "Log Analytics workspace name."
  type        = string
  default     = ""
}

variable "managed_identity_name" {
  description = "User-assigned managed identity name for a future hosted workload."
  type        = string
  default     = ""
}

variable "developer_principal_object_id" {
  description = "Optional Entra user or group object ID for local az login development access. Leave empty to create no developer assignments."
  type        = string
  default     = ""
}

variable "search_sku" {
  description = "Azure AI Search SKU. Basic is the portfolio default; Standard is recommended for production scale."
  type        = string
  default     = "basic"
}

variable "document_intelligence_sku" {
  description = "Document Intelligence SKU."
  type        = string
  default     = "S0"
}

variable "public_network_access_enabled" {
  description = "Enable public endpoints for the disposable developer environment. Set false when private endpoints and private DNS are configured."
  type        = bool
  default     = true
}

variable "storage_allowed_ip_ranges" {
  description = "Optional Storage firewall IPv4 allowlist. When non-empty, Storage denies all other network sources."
  type        = list(string)
  default     = []
}

variable "storage_replication_type" {
  description = "Storage replication type."
  type        = string
  default     = "LRS"
}

variable "log_retention_days" {
  description = "Log Analytics retention period."
  type        = number
  default     = 30
}

variable "entra_api_display_name" {
  description = "Display name for the backend API app registration."
  type        = string
  default     = "MultiDepartmentRag-API"
}

variable "entra_client_display_name" {
  description = "Display name for the Streamlit public client app registration."
  type        = string
  default     = "MultiDepartmentRag-Streamlit"
}

variable "entra_api_identifier_uri" {
  description = "Tenant-unique API App ID URI, e.g. api://<unique-name>."
  type        = string
}

variable "entra_redirect_uris" {
  description = "Exact redirect URIs configured for Streamlit MSAL."
  type        = list(string)
  default     = ["http://localhost:8501"]
}

variable "entra_role_assignments" {
  description = "App role assignments to Entra user or group object IDs. Prefer department security groups."
  type = list(object({
    principal_object_id = string
    role_value          = string
  }))
  default = []

  validation {
    condition = alltrue([
      for assignment in var.entra_role_assignments : contains([
        "rag.admin", "rag.employee", "rag.department.it",
        "rag.department.health", "rag.department.hr", "rag.department.finance"
      ], assignment.role_value)
    ])
    error_message = "Each role_value must match an app role declared by the API application."
  }

  validation {
    condition = length(distinct([
      for assignment in var.entra_role_assignments :
      format("%s-%s", assignment.principal_object_id, assignment.role_value)
    ])) == length(var.entra_role_assignments)
    error_message = "Duplicate principal_object_id and role_value pairs are not allowed."
  }
}

variable "tags" {
  description = "Additional resource tags. Portfolio ownership tags are enforced by the module."
  type        = map(string)
  default     = {}
}
