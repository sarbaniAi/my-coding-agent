# Terraform configuration for Azure infrastructure
# Deploys: Container Apps, Cosmos DB, Key Vault, App Insights

terraform {
  required_version = ">= 1.5.0"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.90"
    }
  }
  backend "azurerm" {
    # Configure your state backend
    # resource_group_name  = "tfstate-rg"
    # storage_account_name = "tfstatedevagent"
    # container_name       = "tfstate"
    # key                  = "devagent.terraform.tfstate"
  }
}

provider "azurerm" {
  features {}
}

# ============================================================================
# Variables
# ============================================================================

variable "project_name" {
  description = "Project name prefix for all resources"
  type        = string
  default     = "devagent"
}

variable "location" {
  description = "Azure region for data residency"
  type        = string
  default     = "eastus"
}

variable "environment" {
  description = "Environment: dev, staging, prod"
  type        = string
  default     = "dev"
}

variable "anthropic_api_key" {
  description = "Anthropic API key (stored in Key Vault)"
  type        = string
  sensitive   = true
}

variable "azure_openai_endpoint" {
  description = "Azure OpenAI endpoint (optional, for data residency)"
  type        = string
  default     = ""
}

variable "azure_openai_key" {
  description = "Azure OpenAI API key"
  type        = string
  sensitive   = true
  default     = ""
}

variable "entra_tenant_id" {
  description = "Azure Entra ID tenant for authentication"
  type        = string
}

variable "entra_client_id" {
  description = "Azure Entra ID app registration client ID"
  type        = string
}

locals {
  prefix = "${var.project_name}-${var.environment}"
  tags = {
    project     = var.project_name
    environment = var.environment
    managed_by  = "terraform"
  }
}

# ============================================================================
# Resource Group
# ============================================================================

resource "azurerm_resource_group" "main" {
  name     = "${local.prefix}-rg"
  location = var.location
  tags     = local.tags
}

# ============================================================================
# Log Analytics + Application Insights (observability)
# ============================================================================

resource "azurerm_log_analytics_workspace" "main" {
  name                = "${local.prefix}-logs"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
  tags                = local.tags
}

resource "azurerm_application_insights" "main" {
  name                = "${local.prefix}-insights"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  workspace_id        = azurerm_log_analytics_workspace.main.id
  application_type    = "other"
  tags                = local.tags
}

# ============================================================================
# Key Vault (secrets management)
# ============================================================================

data "azurerm_client_config" "current" {}

resource "azurerm_key_vault" "main" {
  name                = "${local.prefix}-kv"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  tenant_id           = data.azurerm_client_config.current.tenant_id
  sku_name            = "standard"

  purge_protection_enabled   = true
  soft_delete_retention_days = 7

  tags = local.tags
}

resource "azurerm_key_vault_access_policy" "deployer" {
  key_vault_id = azurerm_key_vault.main.id
  tenant_id    = data.azurerm_client_config.current.tenant_id
  object_id    = data.azurerm_client_config.current.object_id

  secret_permissions = ["Get", "List", "Set", "Delete", "Purge"]
}

resource "azurerm_key_vault_secret" "anthropic_key" {
  name         = "anthropic-api-key"
  value        = var.anthropic_api_key
  key_vault_id = azurerm_key_vault.main.id

  depends_on = [azurerm_key_vault_access_policy.deployer]
}

resource "azurerm_key_vault_secret" "azure_openai_key" {
  count        = var.azure_openai_key != "" ? 1 : 0
  name         = "azure-openai-api-key"
  value        = var.azure_openai_key
  key_vault_id = azurerm_key_vault.main.id

  depends_on = [azurerm_key_vault_access_policy.deployer]
}

# ============================================================================
# Cosmos DB (conversation history, memory, usage tracking)
# ============================================================================

resource "azurerm_cosmosdb_account" "main" {
  name                = "${local.prefix}-cosmos"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  offer_type          = "Standard"
  kind                = "GlobalDocumentDB"

  consistency_policy {
    consistency_level = "Session"
  }

  geo_location {
    location          = azurerm_resource_group.main.location
    failover_priority = 0
  }

  tags = local.tags
}

resource "azurerm_cosmosdb_sql_database" "main" {
  name                = "devagent"
  resource_group_name = azurerm_resource_group.main.name
  account_name        = azurerm_cosmosdb_account.main.name
  throughput          = 400
}

resource "azurerm_cosmosdb_sql_container" "conversations" {
  name                = "conversations"
  resource_group_name = azurerm_resource_group.main.name
  account_name        = azurerm_cosmosdb_account.main.name
  database_name       = azurerm_cosmosdb_sql_database.main.name
  partition_key_paths = ["/user_id"]
  throughput          = 400

  default_ttl = 2592000 # 30 days
}

resource "azurerm_cosmosdb_sql_container" "memories" {
  name                = "memories"
  resource_group_name = azurerm_resource_group.main.name
  account_name        = azurerm_cosmosdb_account.main.name
  database_name       = azurerm_cosmosdb_sql_database.main.name
  partition_key_paths = ["/user_id"]
  throughput          = 400
}

resource "azurerm_cosmosdb_sql_container" "usage" {
  name                = "usage"
  resource_group_name = azurerm_resource_group.main.name
  account_name        = azurerm_cosmosdb_account.main.name
  database_name       = azurerm_cosmosdb_sql_database.main.name
  partition_key_paths = ["/user_id"]
  throughput          = 400

  default_ttl = 7776000 # 90 days
}

# ============================================================================
# Container Apps Environment + App
# ============================================================================

resource "azurerm_container_app_environment" "main" {
  name                       = "${local.prefix}-env"
  location                   = azurerm_resource_group.main.location
  resource_group_name        = azurerm_resource_group.main.name
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id
  tags                       = local.tags
}

resource "azurerm_container_app" "agent" {
  name                         = "${local.prefix}-app"
  container_app_environment_id = azurerm_container_app_environment.main.id
  resource_group_name          = azurerm_resource_group.main.name
  revision_mode                = "Single"
  tags                         = local.tags

  template {
    min_replicas = 0
    max_replicas = 10

    container {
      name   = "devagent"
      image  = "devagent:latest" # Update with your ACR image
      cpu    = 1.0
      memory = "2Gi"

      env {
        name        = "ANTHROPIC_API_KEY"
        secret_name = "anthropic-key"
      }
      env {
        name  = "AZURE_TENANT_ID"
        value = var.entra_tenant_id
      }
      env {
        name  = "AZURE_CLIENT_ID"
        value = var.entra_client_id
      }
      env {
        name  = "COSMOS_ENDPOINT"
        value = azurerm_cosmosdb_account.main.endpoint
      }
      env {
        name  = "APPINSIGHTS_CONNECTION_STRING"
        value = azurerm_application_insights.main.connection_string
      }
    }
  }

  secret {
    name  = "anthropic-key"
    value = var.anthropic_api_key
  }

  ingress {
    external_enabled = true
    target_port      = 8080
    transport        = "http"

    traffic_weight {
      percentage      = 100
      latest_revision = true
    }
  }

  identity {
    type = "SystemAssigned"
  }
}

# Grant Container App access to Key Vault
resource "azurerm_key_vault_access_policy" "container_app" {
  key_vault_id = azurerm_key_vault.main.id
  tenant_id    = data.azurerm_client_config.current.tenant_id
  object_id    = azurerm_container_app.agent.identity[0].principal_id

  secret_permissions = ["Get", "List"]
}

# ============================================================================
# Outputs
# ============================================================================

output "app_url" {
  value       = "https://${azurerm_container_app.agent.ingress[0].fqdn}"
  description = "DevAgent API endpoint"
}

output "cosmos_endpoint" {
  value = azurerm_cosmosdb_account.main.endpoint
}

output "key_vault_uri" {
  value = azurerm_key_vault.main.vault_uri
}

output "app_insights_key" {
  value     = azurerm_application_insights.main.instrumentation_key
  sensitive = true
}
