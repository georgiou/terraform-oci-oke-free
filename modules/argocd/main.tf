terraform {
  required_version = ">= 1.10.0"
  required_providers {
    helm = {
      source  = "hashicorp/helm"
      version = ">= 3.1.1, < 4.0.0"
    }
  }
}

variable "values" {
  description = "Optional non-secret Helm values as YAML strings, applied after the library baseline. Never pass credentials here."
  type        = list(string)
  default     = []
  nullable    = false
}

resource "helm_release" "argocd" {
  name             = "argocd"
  repository       = "https://argoproj.github.io/argo-helm"
  chart            = "argo-cd"
  version          = regex("argo-cd-([0-9.]+)\\.tgz$", trimspace(file("${path.module}/argo-cd.sha256")))[0]
  namespace        = "argocd"
  create_namespace = true
  values           = concat([file("${path.module}/values.yaml")], var.values)
  wait             = true
  timeout          = 600
}
