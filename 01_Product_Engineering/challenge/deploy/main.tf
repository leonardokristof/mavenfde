# What exists around Fiberly that is ours. The GKE clusters, the namespace and the network belong to the DevOps
# department, and the internal AI gateway's service account is set up on the gateway, so this file stays small.

variable "project" {}
variable "region" {}

# Fiberly's images, in the shared Artifact Registry project, told apart by tag.
resource "google_artifact_registry_repository" "fiberly" {
  project       = var.project
  location      = var.region
  repository_id = "fiberly"
  format        = "DOCKER"

  # Old tags go, but the last ten stay, so a rollback always has somewhere to go back to.
  cleanup_policies {
    id     = "keep-last-ten"
    action = "KEEP"
    most_recent_versions { keep_count = 10 }
  }
}
