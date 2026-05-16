variable "project_id" {
  type        = string
  description = "Google Cloud project ID."
}

variable "region" {
  type        = string
  description = "Data residency and deployment region."
  default     = "us-central1"
}

variable "bucket_name" {
  type        = string
  description = "GCS bucket for source files and podcasts."
}

variable "cmek_key_name" {
  type        = string
  description = "Optional Cloud KMS key resource name."
  default     = ""
}

variable "embedding_dimensions" {
  type        = number
  description = "Vector dimensions for text-multilingual-embedding-002."
  default     = 768
}

