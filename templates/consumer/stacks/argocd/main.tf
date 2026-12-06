terraform {
  required_version = ">= 1.13.0, < 2.0.0"
  required_providers {
    helm = {
      source  = "hashicorp/helm"
      version = "3.1.1"
    }
  }
}

variable "kube_context" {
  description = "Verified direct OKE context in the operator's kubeconfig."
  type        = string
  nullable    = false
  validation {
    condition     = trimspace(var.kube_context) != ""
    error_message = "Select an explicit OKE context."
  }
}

variable "kubeconfig_path" {
  description = "Single kubeconfig file containing the selected context."
  type        = string
  default     = "~/.kube/config"
}

provider "helm" {
  kubernetes = {
    config_path    = pathexpand(var.kubeconfig_path)
    config_context = var.kube_context
  }
}

module "argocd" {
  source = var.module_ref == "" ? "${var.modules_source}/argocd" : "${var.modules_source}/argocd?ref=${var.module_ref}"
}
