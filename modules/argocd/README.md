# Argo CD for a small cluster

Installs one `argocd` Helm release in namespace `argocd` on an **existing** Kubernetes cluster. The module owns the controller, not Git credentials, AppProjects or Applications. It creates no OCI resources. The chart is pinned by the archive name in `argo-cd.sha256`; the [baseline values](values.yaml) use a ClusterIP API server, standalone Redis, no Dex or notifications, and zero ApplicationSet replicas.

Use the optional consumer stack (`scripts/new-consumer.sh <dir> --argocd`), or call this submodule from your own root. Supply a configured `hashicorp/helm` v3 provider and keep the backend in that root. For example, in a checkout of this library under a sibling directory:

```hcl
module "argocd" {
  source = "../terraform-oci-oke-free/modules/argocd"
  # Optional: YAML overrides, applied after the baseline. Non-secret values only.
  # values = [file("${path.module}/argocd-values.yaml")]
}
```

For a published library use its Git module source ending in `//modules/argocd?ref=<release-or-commit>`. Upgrading that ref can upgrade the chart: review a saved plan. Do not also install or upgrade the release with Helm CLI or Argo itself. If the release already exists outside this state, identify its owner before adoption. A missing release can be recreated at the next reviewed apply; this is not a health monitor.

Optional offline preview, with Helm 3 and an already available archive: `./render.sh 1.36.4 /path/to/charts`. This helper verifies the archive checksum. The Helm provider fetches the pinned chart version itself and does not use the helper.
