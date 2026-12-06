mock_provider "helm" {}

run "small_cluster_baseline" {
  command = plan
  variables {
    values = ["configs: {cm: {exec.enabled: 'false'}}"]
  }
  assert {
    condition = (
      helm_release.argocd.name == "argocd" && helm_release.argocd.namespace == "argocd" &&
      helm_release.argocd.version == "10.20.4" &&
      yamldecode(helm_release.argocd.values[0]).server.service.type == "ClusterIP" &&
      helm_release.argocd.values[1] == var.values[0]
    )
    error_message = "Expected the pinned internal release followed by the consumer's override."
  }
}
