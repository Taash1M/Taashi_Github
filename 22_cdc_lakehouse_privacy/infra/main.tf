# AWS shape of the same pipeline: S3 warehouse, Glue catalog, and Lake Formation column access.
# Checked with `terraform validate`. It has not been applied to an account.
terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.0" }
  }
}

variable "name" {
  type        = string
  default     = "shop-lakehouse"
  description = "Prefix for resource names."
}

variable "analyst_role_arn" {
  type        = string
  description = "Role that may read everything except personal columns."
}

variable "privacy_role_arn" {
  type        = string
  description = "Role that may also read personal columns, for support and erasure requests."
}

locals {
  personal_columns = ["email", "full_name", "phone"]
  layers           = toset(["log", "current", "ops"])
}

data "aws_caller_identity" "current" {}

resource "aws_kms_key" "lake" {
  description             = "Encrypts the lakehouse bucket"
  enable_key_rotation     = true
  deletion_window_in_days = 30
}

resource "aws_s3_bucket" "lake" {
  bucket = "${var.name}-${data.aws_caller_identity.current.account_id}"
}

resource "aws_s3_bucket_public_access_block" "lake" {
  bucket                  = aws_s3_bucket.lake.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "lake" {
  bucket = aws_s3_bucket.lake.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.lake.arn
    }
    bucket_key_enabled = true
  }
}

# Versioning stays off on purpose. A versioned bucket keeps deleted objects, which would undo erasure.
resource "aws_s3_bucket_versioning" "lake" {
  bucket = aws_s3_bucket.lake.id
  versioning_configuration { status = "Disabled" }
}

resource "aws_glue_catalog_database" "layer" {
  for_each     = local.layers
  name         = each.key
  location_uri = "s3://${aws_s3_bucket.lake.bucket}/${each.key}"
}

resource "aws_lakeformation_permissions" "analyst_customers" {
  principal   = var.analyst_role_arn
  permissions = ["SELECT"]
  table_with_columns {
    database_name         = aws_glue_catalog_database.layer["current"].name
    name                  = "customers"
    wildcard              = true
    excluded_column_names = local.personal_columns
  }
}

resource "aws_lakeformation_permissions" "privacy_customers" {
  principal   = var.privacy_role_arn
  permissions = ["SELECT"]
  table {
    database_name = aws_glue_catalog_database.layer["current"].name
    name          = "customers"
  }
}

output "warehouse" {
  value       = "s3://${aws_s3_bucket.lake.bucket}"
  description = "Set WAREHOUSE to this value and use the Glue catalog type."
}
