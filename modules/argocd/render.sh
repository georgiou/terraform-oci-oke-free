#!/bin/sh
# Render only. The checksum file pins both the upstream version and its bytes.
set -eu
kube_version=${1:?pass the target Kubernetes version}
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
read -r _ archive < "$base/argo-cd.sha256"
cd -- "${2:?pass the directory containing the pinned chart archive}"
sha256sum -c "$base/argo-cd.sha256" >&2
KUBECONFIG=/dev/null helm template argocd "./$archive" --namespace argocd \
  --kube-version "$kube_version" --values "$base/values.yaml"
