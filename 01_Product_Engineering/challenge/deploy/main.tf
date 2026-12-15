# What exists around Fiberly that is ours. The GKE clusters, the namespace and the network belong to the DevOps
# department, and the internal AI gateway's service account is set up on the gateway, so this file stays small.

terraform {
  required_version = ">= 1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
  # The state lives in a bucket in our project, never on a laptop. Its name is DevOps's to give.
  backend "gcs" {
    bucket = "<terraform-state-bucket>"
    prefix = "fiberly"
  }
}

# Run as the person or CI job applying it, with their Google credentials; no key file in the repo.
provider "google" {
  project = var.project
  region  = var.region
}

variable "project" {
  type        = string
  description = "The GCP project DevOps creates for Fiberly"
}

variable "region" {
  type        = string
  description = "An EU region, where the registry keeps the images"
}

# Fiberly's images, in Artifact Registry, told apart by tag.
resource "google_artifact_registry_repository" "fiberly" {
  location      = var.region
  repository_id = "fiberly"
  format        = "DOCKER"

  # The last ten versions stay, so a rollback always has somewhere to go back to.
  cleanup_policies {
    id     = "keep-last-ten"
    action = "KEEP"
    most_recent_versions { keep_count = 10 }
  }
  # Anything else older than 30 days goes, starting with layers no tag points at.
  cleanup_policies {
    id     = "delete-old"
    action = "DELETE"
    condition { older_than = "2592000s" }
  }
}
